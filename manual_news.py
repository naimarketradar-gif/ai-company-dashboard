"""公式記事を手動で確認した後、ニュース候補をMac内に記録する。"""

from datetime import date
import fcntl
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

import pandas as pd

from news_data import OFFICIAL_SOURCES, is_valid_url, load_news


DATA_DIR = Path(__file__).resolve().parent / "data"
PUBLISHED_PATH = DATA_DIR / "news.csv"
MANUAL_PATH = DATA_DIR / "manual_candidates.csv"
RSS_PATH = DATA_DIR / "rss_candidates.csv"
NVIDIA_RSS_PATH = DATA_DIR / "nvidia_rss_candidates.csv"
MANUAL_COLUMNS = ["企業", "発表日", "日本語タイトル", "公式URL"]


def validate_candidate(company: str, published_date: str, title: str, url: str) -> list[str]:
    """手入力した日付・見出し・公式URLを確認する。"""
    company = company.strip()
    published_date = published_date.strip()
    title = " ".join(title.split())
    url = url.strip()

    if company not in OFFICIAL_SOURCES:
        raise ValueError("対応する企業名を入力してください。")
    try:
        if date.fromisoformat(published_date).isoformat() != published_date:
            raise ValueError
    except ValueError:
        raise ValueError("発表日は YYYY-MM-DD 形式で正しく入力してください。") from None
    if not title or any(ord(char) < 32 or ord(char) == 127 for char in title):
        raise ValueError("自分の言葉で日本語タイトルを入力してください。")
    if title.lstrip("\ufeff\u200b\u200c\u200d\u2060").startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠")):
        raise ValueError("日本語タイトルの先頭に数式として扱われる記号を使用しないでください。")
    if not is_valid_url(url, company):
        raise ValueError("企業に対応する公式記事のHTTPS URLを入力してください。")
    return [company, published_date, title, url]


def url_key(url: str) -> str:
    """同じ記事の末尾スラッシュの違いを無視して比較する。"""
    parsed = urlsplit(url.strip())
    return parsed.netloc.lower() + parsed.path.rstrip("/")


def read_manual_candidates(path: Path) -> pd.DataFrame:
    """既存の手動候補を確認し、入力に不備があれば読み込みを中断する。"""
    try:
        rows = pd.read_csv(path, encoding="utf-8-sig", dtype=str, keep_default_na=False)
    except FileNotFoundError:
        return pd.DataFrame(columns=MANUAL_COLUMNS)
    if rows.columns.tolist() != MANUAL_COLUMNS or not isinstance(rows.index, pd.RangeIndex):
        raise ValueError("手動候補CSVの列構成が違います。")
    for row in rows.itertuples(index=False, name=None):
        validate_candidate(*row)
    if rows["公式URL"].map(url_key).duplicated().any():
        raise ValueError("手動候補CSVに重複したURLがあります。")
    return rows


def save_manual_candidate(
    company: str, published_date: str, title: str, url: str,
    published_path: Path = PUBLISHED_PATH, candidate_path: Path = MANUAL_PATH,
) -> tuple[bool, int]:
    """公開済み・手動登録済みの記事を除き、候補CSVへ保存する。"""
    candidate = validate_candidate(company, published_date, title, url)
    if candidate_path.resolve() in {published_path.resolve(), RSS_PATH.resolve(), NVIDIA_RSS_PATH.resolve()}:
        raise ValueError("候補の保存先には専用の手動候補CSVを指定してください。")

    candidate_path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = candidate_path.with_name(f".{candidate_path.stem}.lock")
    with lock_path.open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        published, messages = load_news(published_path)
        if messages:
            raise ValueError("公開用CSVに不備があります。修正してから登録してください。")

        previous = read_manual_candidates(candidate_path)
        known_urls = set(published["公式URL"].map(url_key)) | set(previous["公式URL"].map(url_key))
        if url_key(candidate[-1]) in known_urls:
            return False, len(previous)

        new_row = pd.DataFrame([candidate], columns=MANUAL_COLUMNS)
        combined = pd.concat([previous, new_row], ignore_index=True)
        with TemporaryDirectory(prefix=".manual-candidates-", dir=candidate_path.parent) as temp:
            temp_path = Path(temp) / candidate_path.name
            combined.to_csv(temp_path, index=False, encoding="utf-8-sig")
            temp_path.replace(candidate_path)

    return True, len(combined)


def main() -> int:
    print("ブラウザで公式記事を読んで確認した情報を入力してください。")
    try:
        company = input("企業名（OpenAI / Anthropic / NVIDIA / Google DeepMind）: ")
        published_date = input("発表日（YYYY-MM-DD）: ")
        title = input("自分の言葉でまとめた日本語タイトル: ")
        url = input("公式記事のURL: ")
        added, total = save_manual_candidate(company, published_date, title, url)
    except (EOFError, KeyboardInterrupt):
        print("\n登録を中止しました。")
        return 1
    except (OSError, UnicodeError, pd.errors.ParserError):
        print("CSVの読み込み・保存に失敗しました。", file=sys.stderr)
        return 1
    except ValueError as error:
        print(f"登録を中断しました。{error}", file=sys.stderr)
        return 1

    if added:
        print(f"候補を1件追加しました。手動候補CSV合計: {total}件")
        print(f"保存先: {MANUAL_PATH}")
    else:
        print("すでに公開済み、または手動候補に登録済みのURLです。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
