"""公式原文を確認した日本語ニュースを、公開用CSVへ重複なく追加する。"""

import argparse
import fcntl
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import pandas as pd

from manual_news import url_key
from news_data import IMPORTANCE_COLUMN, NEWS_COLUMNS, load_news


PUBLISHED_PATH = Path(__file__).resolve().parent / "data" / "news.csv"
COLUMNS = [*NEWS_COLUMNS, IMPORTANCE_COLUMN]


def read_verified_csv(path: Path, *, draft: bool = False) -> pd.DataFrame:
    """公開用の列だけを受け付け、全件を検証してから返す。"""
    rows = pd.read_csv(path, encoding="utf-8-sig", dtype=str, keep_default_na=False)
    allowed = [COLUMNS] if draft else [COLUMNS, NEWS_COLUMNS]
    if rows.columns.tolist() not in allowed or not isinstance(rows.index, pd.RangeIndex):
        raise ValueError("CSVの列構成が公開用フォーマットと一致しません。")
    _, messages = load_news(path)
    if messages:
        raise ValueError("CSVに不正な日付、URL、空欄、または重要度があります。")
    if IMPORTANCE_COLUMN not in rows:
        rows[IMPORTANCE_COLUMN] = ""
    if draft:
        for column in ("カテゴリ", "日本語タイトル", "日本語要約"):
            if rows[column].str.lstrip(" \t\r\n\ufeff\u200b\u200c\u200d\u2060").str.startswith(
                ("=", "+", "-", "@", "＝", "＋", "－", "＠")
            ).any():
                raise ValueError("CSVに数式として扱われる文字列が含まれています。")
    return rows


def publish_reviewed_news(draft_path: Path, published_path: Path = PUBLISHED_PATH) -> tuple[int, int]:
    """確認済みの行を追加し、既存記事を保存したまま公開用CSVを更新する。"""
    if draft_path.resolve() == published_path.resolve():
        raise ValueError("確認済みCSVと公開用CSVは別のファイルを指定してください。")
    reviewed = read_verified_csv(draft_path, draft=True)
    lock_path = published_path.with_name(f".{published_path.stem}.lock")
    with lock_path.open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        previous = read_verified_csv(published_path)
        known = previous["公式URL"].map(url_key)
        if known.duplicated().any():
            raise ValueError("公開用CSVに重複があります。先に修正してください。")
        keys = reviewed["公式URL"].map(url_key)
        additions = reviewed.loc[~keys.isin(known) & ~keys.duplicated()]
        combined = pd.concat([previous, additions], ignore_index=True)
        if not additions.empty:
            with TemporaryDirectory(prefix=".published-news-", dir=published_path.parent) as temp:
                temp_path = Path(temp) / published_path.name
                combined.to_csv(temp_path, index=False, encoding="utf-8")
                temp_path.replace(published_path)
    return len(additions), len(combined)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("draft", type=Path, help="確認済みの日本語ニュースCSV")
    args = parser.parse_args()
    try:
        added, total = publish_reviewed_news(args.draft)
    except (OSError, UnicodeError, pd.errors.ParserError, pd.errors.EmptyDataError):
        print("CSVの読み込み・保存に失敗しました。", file=sys.stderr)
        return 1
    except ValueError as error:
        print(f"登録を中断しました。{error}", file=sys.stderr)
        return 1
    print(f"新規追加: {added}件 / 公開用CSV合計: {total}件")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
