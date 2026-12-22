"""確認済みの英文メモをローカルLLMに送り、日本語要約の下書きを作成する。"""

import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

import requests


BASE_DIR = Path(__file__).resolve().parent
PROMPT_PATH = BASE_DIR / "summary_prompt.txt"
DRAFT_PATH = BASE_DIR / "data" / "summary_draft.json"
TOKEN_PATH = BASE_DIR / "data" / ".summary_token"
MODEL = "qwen3-8b-local"
MAX_INPUT_BYTES = 8000
MAX_OUTPUT_BYTES = 1024 * 1024


def read_fact_notes(path: Path) -> str:
    """手動で準備した事実メモだけを読み込む。"""
    with path.open("rb") as file:
        content = file.read(MAX_INPUT_BYTES + 1)
    if len(content) > MAX_INPUT_BYTES:
        raise ValueError("入力が長すぎます。重要な事実を8000バイト以内に整理してください。")
    notes = content.decode("utf-8-sig").strip()
    if not notes:
        raise ValueError("英文の事実メモを入力してください。")
    return notes


def validate_summary(result: object) -> dict[str, str]:
    """出力の形式を確認する。内容の正誤は原文との照合で確認する。"""
    if not isinstance(result, dict) or set(result) != {"title", "summary"}:
        raise ValueError("要約のJSON形式が正しくありません。")
    for key, limit in (("title", 60), ("summary", 220)):
        value = result[key]
        if (
            not isinstance(value, str)
            or not value.strip()
            or len(value) > limit
            or any(ord(char) < 32 or ord(char) == 127 for char in value)
            or value.lstrip(" \ufeff\u200b\u200c\u200d\u2060").startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠"))
        ):
            raise ValueError("日本語タイトル・要約の文字数または形式を確認してください。")
    return result


def summarize_locally(notes: str, token: str, port: int = 1234) -> tuple[dict[str, str], float]:
    """Mac内の専用モデルへ1回だけリクエストを送り、処理時間を計測する。"""
    if not token or len(token) > 512 or any(not 33 <= ord(char) <= 126 for char in token):
        raise ValueError("ローカルサーバー専用の認証トークンを設定してください。")
    if not 1 <= port <= 65535:
        raise ValueError("ポート番号は1〜65535を指定してください。")
    if not notes.strip() or len(notes.encode("utf-8")) > MAX_INPUT_BYTES:
        raise ValueError("入力の長さを確認してください。")
    prompt = PROMPT_PATH.read_text(encoding="utf-8")
    payload = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": prompt},
            {"role": "user", "content": notes},
        ],
        "temperature": 0.1,
        "max_tokens": 512,
        "stream": False,
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": "news_summary",
                "strict": True,
                "schema": {
                    "type": "object",
                    "properties": {"title": {"type": "string"}, "summary": {"type": "string"}},
                    "required": ["title", "summary"],
                    "additionalProperties": False,
                },
            },
        },
    }
    started = perf_counter()
    with requests.Session() as session:
        # 環境変数によるプロキシや認証情報を使わず、固定のローカルアドレスに接続する。
        session.trust_env = False
        with session.post(
            f"http://127.0.0.1:{port}/v1/chat/completions", json=payload,
            headers={"Authorization": f"Bearer {token}"},
            timeout=(5, 120), allow_redirects=False, stream=True,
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


def save_draft(result: dict[str, str], elapsed: float) -> None:
    """確認前の下書きを非公開ファイルに保存する。"""
    record = {**validate_summary(result), "model": MODEL, "seconds": round(elapsed, 3), "review_status": "未確認"}
    with TemporaryDirectory(prefix=".summary-", dir=DRAFT_PATH.parent) as folder:
        temporary = Path(folder) / DRAFT_PATH.name
        with temporary.open("w", encoding="utf-8") as file:
            json.dump(record, file, ensure_ascii=False, indent=2)
            file.write("\n")
        temporary.replace(DRAFT_PATH)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("notes", type=Path, help="公式記事を確認して手動で作成した英文メモ")
    parser.add_argument("--port", type=int, default=1234, help="ローカルサーバーのポート番号")
    args = parser.parse_args()
    try:
        notes = read_fact_notes(args.notes)
        if not TOKEN_PATH.is_file():
            raise ValueError("認証トークンのファイル data/.summary_token を作成してください。")
        token = TOKEN_PATH.read_text(encoding="utf-8").strip()
        result, elapsed = summarize_locally(notes, token, args.port)
        save_draft(result, elapsed)
    except requests.RequestException:
        print("ローカルサーバーに接続できないか、応答時間を超えました。Mac内の設定を確認してください。", file=sys.stderr)
        return 1
    except (OSError, UnicodeError, ValueError) as error:
        print(f"要約処理を中断しました。{error}", file=sys.stderr)
        return 1
    print(f"下書きを保存しました（未確認）。処理時間: {elapsed:.2f}秒")
    print(DRAFT_PATH)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
