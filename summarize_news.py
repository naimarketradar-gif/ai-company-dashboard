"""確認済みの記事・英文メモをローカルLLMで要約し、未確認の下書きを保存する。"""

import argparse
import csv
from dataclasses import asdict
import json
from pathlib import Path
import re
# LM Studioの固定CLIを引数リストで直接起動するために使用する。
import subprocess  # nosec B404
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

import requests

from fetch_article import APPROVED_ARTICLES, Article, fetch_articles


BASE_DIR = Path(__file__).resolve().parent
PROMPT_PATH = BASE_DIR / "summary_prompt.txt"
DRAFT_PATH = BASE_DIR / "data" / "summary_draft.json"
TOKEN_PATH = BASE_DIR / "data" / ".summary_token"
ARTICLE_DRAFT_PATH = BASE_DIR / "data" / "article_summaries.csv"
ARTICLE_SOURCE_PATH = BASE_DIR / "data" / "article_sources.json"
MODEL = "qwen3-8b-local"
MAX_INPUT_BYTES = 26000
MAX_OUTPUT_BYTES = 1024 * 1024
DRAFT_COLUMNS = ["企業", "発表日", "日本語タイトル", "日本語要約", "重要ポイント1", "重要ポイント2", "重要ポイント3",
                 "重要な数値・条件", "原文タイトル", "原文著者", "公式URL", "ライセンス", "処理時間（秒）", "確認状況"]


def read_fact_notes(path: Path) -> str:
    """手動で準備した事実メモを読み込む。"""
    with path.open("rb") as file:
        content = file.read(MAX_INPUT_BYTES + 1)
    if len(content) > MAX_INPUT_BYTES:
        raise ValueError("入力が長すぎます。事実を要約用の長さ上限以内に整理してください。")
    notes = content.decode("utf-8-sig").strip()
    if not notes:
        raise ValueError("英文の事実メモを入力してください。")
    return notes


def valid_text(value: object, limit: int, *, csv_cell: bool = True) -> bool:
    return (
        isinstance(value, str) and bool(value.strip()) and len(value) <= limit
        and not any(ord(char) < 32 or ord(char) == 127 for char in value)
        and (not csv_cell or not value.lstrip(" \ufeff\u200b\u200c\u200d\u2060").startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠")))
    )


def validate_summary(result: object) -> dict:
    """JSONの構造と文字列を検査する。内容の正しさは原文との照合で確認する。"""
    if not isinstance(result, dict) or set(result) != {"title", "summary", "points", "numbers"}:
        raise ValueError("要約のJSON形式が正しくありません。")
    if not valid_text(result["title"], 60) or not valid_text(result["summary"], 220):
        raise ValueError("日本語タイトル・要約の文字数または形式を確認してください。")
    points = result["points"]
    if not isinstance(points, list) or len(points) != 3 or not all(valid_text(point, 70) for point in points):
        raise ValueError("重要ポイントは3件必要です。")
    if len(set(points)) != 3:
        raise ValueError("重要ポイントが重複しています。")
    numbers = result["numbers"]
    if not isinstance(numbers, list) or len(numbers) > 5:
        raise ValueError("重要な数値は最大5件です。")
    for number in numbers:
        if (not isinstance(number, dict) or set(number) != {"value", "context"}
                or not valid_text(number["value"], 40, csv_cell=False) or not valid_text(number["context"], 80)):
            raise ValueError("重要な数値・条件の形式を確認してください。")
    return result


def check_numbers(numbers: list[dict], source: str) -> list[dict]:
    """原文との文字照合を行う。数値の意味や比較条件は人が確認する。"""
    normalized_source = " ".join(source.split()).casefold()
    checked = []
    for number in numbers:
        value = " ".join(number["value"].split()).casefold()
        found = re.search(r"(?<!\w)" + re.escape(value) + r"(?!\w)", normalized_source) is not None
        checked.append({**number, "literal_match": found})
    return checked


def summarize_locally(notes: str, token: str, port: int = 1234) -> tuple[dict, float]:
    """Mac内の専用モデルへ1回だけリクエストし、処理時間を計測する。"""
    if not token or len(token) > 512 or any(not 33 <= ord(char) <= 126 for char in token):
        raise ValueError("ローカルサーバー専用の認証トークンを設定してください。")
    if not 1 <= port <= 65535:
        raise ValueError("ポート番号は1〜65535を指定してください。")
    if not notes.strip() or len(notes.encode("utf-8")) > MAX_INPUT_BYTES:
        raise ValueError("入力の長さを確認してください。")
    prompt = PROMPT_PATH.read_text(encoding="utf-8")
    schema = {
        "type": "object",
        "properties": {
            "title": {"type": "string"}, "summary": {"type": "string"},
            "points": {"type": "array", "items": {"type": "string"}, "minItems": 3, "maxItems": 3},
            "numbers": {"type": "array", "maxItems": 5, "items": {
                "type": "object", "properties": {"value": {"type": "string"}, "context": {"type": "string"}},
                "required": ["value", "context"], "additionalProperties": False,
            }},
        },
        "required": ["title", "summary", "points", "numbers"], "additionalProperties": False,
    }
    payload = {
        "model": MODEL,
        "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": notes}],
        "temperature": 0.1, "max_tokens": 1024, "reasoning_effort": "none", "stream": False,
        "response_format": {"type": "json_schema", "json_schema": {"name": "news_summary", "strict": True, "schema": schema}},
    }
    started = perf_counter()
    with requests.Session() as session:
        session.trust_env = False
        with session.post(
            f"http://127.0.0.1:{port}/v1/chat/completions", json=payload,
            headers={"Authorization": f"Bearer {token}"},
            timeout=(5, 150), allow_redirects=False, stream=True,
        ) as response:
            if response.status_code != 200:
                raise ValueError(f"ローカルモデルの応答エラー（HTTP {response.status_code}）。モデルを確認してください。")
            body = bytearray()
            for chunk in response.iter_content(chunk_size=16384):
                body.extend(chunk)
                if len(body) > MAX_OUTPUT_BYTES:
                    raise ValueError("ローカルモデルの応答がサイズ上限を超えました。")
    elapsed = perf_counter() - started
    try:
        data = json.loads(body)
        choice = data["choices"][0]
        if data["model"] != MODEL or choice["finish_reason"] != "stop":
            raise ValueError("指定モデルの応答が途中で終了したか、モデルが一致しません。")
        result = json.loads(choice["message"]["content"])
    except (TypeError, KeyError, IndexError, UnicodeError, json.JSONDecodeError):
        raise ValueError("ローカルモデルの応答形式が正しくありません。") from None
    return validate_summary(result), elapsed


def summarize_with_cli(source: str) -> tuple[dict, float]:
    """公開記事に限り、LM StudioのローカルCLIで要約する。認証情報は不要。"""
    if not source.strip() or len(source.encode("utf-8")) > MAX_INPUT_BYTES:
        raise ValueError("記事本文の長さを確認してください。")
    executable = Path.home() / ".lmstudio" / "bin" / "lms"
    if not executable.is_file():
        raise ValueError("LM Studioの公式CLIが見つかりません。")
    prompt = PROMPT_PATH.read_text(encoding="utf-8")
    started = perf_counter()
    try:
        # 固定実行ファイルにシェルを使わず引数を渡す。
        response = subprocess.run(  # nosec B603
            [str(executable), "chat", MODEL, "--dont-fetch-catalog", "--reasoning", "off",
             "--system-prompt", prompt, "--prompt", source],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=150, check=True,
        )
    except (subprocess.TimeoutExpired, subprocess.CalledProcessError):
        raise ValueError("LM StudioのCLIが終了できなかったか、要約に失敗しました。") from None
    elapsed = perf_counter() - started
    if len(response.stdout.encode("utf-8")) > MAX_OUTPUT_BYTES:
        raise ValueError("ローカルモデルの応答がサイズ上限を超えました。")
    # CLIの端末表示用エスケープだけを取り除き、JSONの構造を検証する。
    output = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", response.stdout).strip()
    try:
        result = json.loads(output)
    except json.JSONDecodeError:
        raise ValueError("ローカルCLIの要約JSON形式が正しくありません。") from None
    return validate_summary(result), elapsed


def save_draft(result: dict, elapsed: float, notes: str = "") -> None:
    """手動メモの確認前下書きを従来の非公開JSONに保存する。"""
    record = {**validate_summary(result), "model": MODEL, "seconds": round(elapsed, 3), "review_status": "未確認"}
    record["numbers"] = check_numbers(result["numbers"], notes)
    with TemporaryDirectory(prefix=".summary-", dir=DRAFT_PATH.parent) as folder:
        temporary = Path(folder) / DRAFT_PATH.name
        temporary.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temporary.replace(DRAFT_PATH)


def make_article_row(article: Article, result: dict, elapsed: float, source: str) -> dict:
    """著者・出典・ライセンスを保持した未確認CSVの1行を作る。"""
    validate_summary(result)
    if not valid_text(article.title, 300):
        raise ValueError("原文タイトルのCSV形式を確認してください。")
    row = [article.company, article.published, result["title"], result["summary"], *result["points"],
           json.dumps(check_numbers(result["numbers"], source), ensure_ascii=False), article.title,
           article.author, article.url, article.license_url, round(elapsed, 3), "未確認"]
    return dict(zip(DRAFT_COLUMNS, row))


def save_article_drafts(articles: list[Article], rows: list[dict], output_dir: Path | None = None) -> None:
    """1回の処理結果をローカルに保存する。公開CSVへは書き込まない。"""
    draft_path = ARTICLE_DRAFT_PATH
    articles_path = ARTICLE_SOURCE_PATH
    if output_dir is not None:
        output_dir.mkdir(parents=True, exist_ok=True)
        draft_path = output_dir / draft_path.name
        articles_path = output_dir / articles_path.name
    with TemporaryDirectory(prefix=".article-", dir=draft_path.parent) as folder:
        csv_path = Path(folder) / draft_path.name
        source_path = Path(folder) / articles_path.name
        with csv_path.open("w", encoding="utf-8-sig", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=DRAFT_COLUMNS)
            writer.writeheader()
            writer.writerows(rows)
        source_path.write_text(json.dumps([asdict(article) for article in articles], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        source_path.replace(articles_path)
        csv_path.replace(draft_path)


def summarize_articles(
    urls: list[str], token: str | None, port: int = 1234, *,
    local_cli: bool = False, output_dir: Path | None = None,
) -> list[dict]:
    """明示指定された公式記事を取得し、すべて検証後に下書きCSVを保存する。"""
    if not local_cli and not token:
        raise ValueError("ローカルサーバー専用の認証トークンを設定してください。")
    articles = fetch_articles(urls)
    rows = []
    for article in articles:
        source = f"Article: {article.title}\nDate: {article.published}\n{article.text}"
        if local_cli:
            result, elapsed = summarize_with_cli(source)
        else:
            result, elapsed = summarize_locally(source, token, port)
        rows.append(make_article_row(article, result, elapsed, source))
        print(f"{article.published} の要約完了: {elapsed:.2f}秒（未確認）")
    save_article_drafts(articles, rows, output_dir)
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("notes", type=Path, nargs="?", help="公式記事を確認して手動で作成した英文メモ")
    parser.add_argument("--article", action="append", choices=APPROVED_ARTICLES, help="許可確認済みの記事URL（複数指定可）")
    parser.add_argument("--all-approved", action="store_true", help="許可確認済みの全記事を取得して要約する")
    parser.add_argument("--local-cli", action="store_true", help="公開記事だけをLM Studio公式CLIで要約（HTTP認証情報不要）")
    parser.add_argument("--output-dir", type=Path, help="記事の出力先（例: data/.article-chrome-retest）")
    parser.add_argument("--port", type=int, default=1234, help="ローカルサーバーのポート番号")
    args = parser.parse_args()
    if sum(bool(value) for value in (args.notes, args.article, args.all_approved)) != 1:
        parser.error("英文メモ、--article、--all-approved のいずれかを指定してください。")
    if args.notes and args.local_cli:
        parser.error("--local-cli は許可確認済みの公開記事だけに使用できます。")
    if args.notes and args.output_dir is not None:
        parser.error("--output-dir は記事URLを指定した場合に使用できます。")
    try:
        token = None
        if not args.local_cli:
            if not TOKEN_PATH.is_file():
                raise ValueError("認証トークンのファイル data/.summary_token を作成してください。")
            token = TOKEN_PATH.read_text(encoding="utf-8").strip()
        if args.notes:
            notes = read_fact_notes(args.notes)
            result, elapsed = summarize_locally(notes, token, args.port)
            save_draft(result, elapsed, notes)
            print(f"下書きを保存しました（未確認）。処理時間: {elapsed:.2f}秒\n{DRAFT_PATH}")
        else:
            urls = list(APPROVED_ARTICLES) if args.all_approved else args.article
            rows = summarize_articles(urls, token, args.port, local_cli=args.local_cli, output_dir=args.output_dir)
            draft_path = ARTICLE_DRAFT_PATH if args.output_dir is None else args.output_dir / ARTICLE_DRAFT_PATH.name
            print(f"未確認の要約 {len(rows)}件を保存しました。\n{draft_path}")
    except requests.RequestException:
        print("記事またはローカルサーバーに接続できないか、応答時間を超えました。", file=sys.stderr)
        return 1
    except (OSError, UnicodeError, ValueError) as error:
        print(f"要約処理を中断しました。{error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
