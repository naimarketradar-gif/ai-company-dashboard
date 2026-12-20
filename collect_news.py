"""OpenAIの公式RSSから、確認用のニュース候補を収集する。"""

from datetime import timezone
from email.utils import parsedate_to_datetime
import fcntl
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

import feedparser
import pandas as pd
import requests

from news_data import is_valid_url, load_news


DATA_DIR = Path(__file__).resolve().parent / "data"
PUBLISHED_PATH = DATA_DIR / "news.csv"
CANDIDATE_PATH = DATA_DIR / "rss_candidates.csv"
RSS_URL = "https://openai.com/news/rss.xml"
COMPANY = "OpenAI"
CANDIDATE_COLUMNS = ["企業", "公開日時（UTC）", "原文タイトル", "公式URL"]
MAX_ARTICLES = 30
MAX_FEED_BYTES = 5 * 1024 * 1024
# OpenAI公式RSSの取得に関する許可を確認するまで、通信を停止する。
RSS_AUTO_FETCH_ENABLED = False


def fetch_rss() -> bytes:
    """公開RSSを1回だけ取得する。通信エラーや大きすぎる応答では中断する。"""
    if not RSS_AUTO_FETCH_ENABLED:
        raise ValueError("RSS自動取得は停止中です。")

    headers = {
        "User-Agent": "KijiOru/1.0 (personal RSS reader)",
        "Accept": "application/rss+xml, application/xml, text/xml",
    }
    with requests.get(
        RSS_URL, headers=headers, timeout=(10, 25), allow_redirects=False, stream=True
    ) as response:
        if response.status_code != 200:
            raise ValueError(f"RSSを取得できませんでした（HTTP {response.status_code}）。")

        content_type = response.headers.get("Content-Type", "").split(";")[0].strip().lower()
        if content_type not in {"application/rss+xml", "application/xml", "text/xml"}:
            raise ValueError("RSSの応答形式がXMLではありません。")
        payload = bytearray()
        for chunk in response.iter_content(chunk_size=65536):
            payload.extend(chunk)
            if len(payload) > MAX_FEED_BYTES:
                raise ValueError("RSSの応答がサイズ上限を超えました。")
        return bytes(payload)


def canonical_url(url: str) -> str | None:
    """許可済みの記事URLを統一し、末尾スラッシュの違いによる重複を防ぐ。"""
    if not is_valid_url(url, COMPANY):
        return None
    path = urlsplit(url).path.rstrip("/")
    return f"https://openai.com{path}/"


def parse_rss(payload: bytes) -> pd.DataFrame:
    """公開日時・タイトル・URLを抽出し、最新30件の候補を返す。"""
    xml = payload.decode("utf-8-sig").upper()
    if "\x00" in xml or "<!DOCTYPE" in xml or "<!ENTITY" in xml:
        raise ValueError("安全のため、DTDや外部実体を含むRSSの処理を中断しました。")

    feed = feedparser.parse(payload, resolve_relative_uris=False)
    if feed.bozo or not feed.version.startswith("rss"):
        raise ValueError("RSSの形式が正しくありません。")

    articles = []
    for entry in feed.entries:
        url = canonical_url(entry.get("link", ""))
        title = " ".join(entry.get("title", "").split())
        published = entry.get("published")
        if not url or not title or not published:
            continue
        try:
            # RSSの公開時刻を厳密に読み、UTCへ統一する。
            published_at = parsedate_to_datetime(published)
            if published_at.tzinfo is None:
                continue
            published_at = published_at.astimezone(timezone.utc)
        except (TypeError, ValueError, OverflowError):
            continue

        # 表計算ソフトで原文タイトルが数式として実行されるのを防ぐ。
        if title.lstrip("\ufeff\u200b\u200c\u200d\u2060").startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠")):
            title = "'" + title

        articles.append([COMPANY, published_at.isoformat(), title, url])

    news = pd.DataFrame(articles, columns=CANDIDATE_COLUMNS)
    return (
        news.sort_values("公開日時（UTC）", ascending=False, kind="stable")
        .drop_duplicates(subset="公式URL")
        .head(MAX_ARTICLES)
        .reset_index(drop=True)
    )


def read_candidates(path: Path) -> pd.DataFrame:
    """既存の候補CSVを読み込む。壊れたファイルは上書きしない。"""
    try:
        candidates = pd.read_csv(path, encoding="utf-8-sig", dtype=str, keep_default_na=False)
    except FileNotFoundError:
        return pd.DataFrame(columns=CANDIDATE_COLUMNS)

    if candidates.columns.tolist() != CANDIDATE_COLUMNS or not isinstance(candidates.index, pd.RangeIndex):
        raise ValueError("候補CSVの列構成が違います。ファイルを確認してください。")

    urls = candidates["公式URL"].map(canonical_url)
    dates = pd.to_datetime(candidates["公開日時（UTC）"], format="ISO8601", errors="coerce", utc=True)
    if (
        candidates.eq("").any().any()
        or not candidates["企業"].eq(COMPANY).all()
        or urls.isna().any()
        or urls.duplicated().any()
        or dates.isna().any()
    ):
        raise ValueError("既存の候補CSVに不正または重複したデータがあります。")
    return candidates


def save_candidates(
    articles: pd.DataFrame, published_path: Path = PUBLISHED_PATH, candidate_path: Path = CANDIDATE_PATH
) -> tuple[int, int]:
    """公開済み・収集済みURLを除外して候補に追記する。追加件数と合計件数を返す。"""
    if published_path.resolve() == candidate_path.resolve():
        raise ValueError("公開用CSVと候補CSVには別のファイルを指定してください。")

    candidate_path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = candidate_path.with_name(f".{candidate_path.stem}.lock")
    # 同じフォルダで同時に収集しても、読み込みと保存が重ならないようにする。
    with lock_path.open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        published, messages = load_news(published_path)
        if messages:
            raise ValueError("公開用CSVに不備があります。修正してから収集してください。")

        previous = read_candidates(candidate_path)
        published_urls = published.loc[published["企業"] == COMPANY, "公式URL"]
        seen_urls = set(published_urls.map(canonical_url)) | set(previous["公式URL"].map(canonical_url))
        additions = articles.loc[~articles["公式URL"].isin(seen_urls)]
        combined = pd.concat([previous, additions], ignore_index=True)

        if not additions.empty or not candidate_path.exists():
            # 完成したCSVを一時ファイルから置き換え、処理中断による破損を防ぐ。
            with TemporaryDirectory(prefix=".rss-candidates-", dir=candidate_path.parent) as temp:
                temp_path = Path(temp) / candidate_path.name
                combined.to_csv(temp_path, index=False, encoding="utf-8-sig")
                temp_path.replace(candidate_path)

    return len(additions), len(combined)


def main() -> int:
    if not RSS_AUTO_FETCH_ENABLED:
        print("RSS自動取得は停止中です。公式記事を手動で確認した場合は python manual_news.py を使用してください。")
        return 0

    try:
        articles = parse_rss(fetch_rss())
        added, total = save_candidates(articles)
    except requests.RequestException:
        print("RSSとのHTTPS通信に失敗しました。接続状態を確認してください。", file=sys.stderr)
        return 1
    except (OSError, UnicodeError, pd.errors.ParserError, pd.errors.EmptyDataError):
        print("RSSまたはCSVの読み込み・保存に失敗しました。", file=sys.stderr)
        return 1
    except ValueError as error:
        print(f"収集を中断しました。{error}", file=sys.stderr)
        return 1

    print(f"最新RSS候補: {len(articles)}件 / 新規追加: {added}件 / 候補CSV合計: {total}件")
    print(f"保存先: {CANDIDATE_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
