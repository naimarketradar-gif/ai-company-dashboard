"""利用条件を確認済みの公式記事だけを、低頻度で取得・本文抽出する。"""

import argparse
from dataclasses import dataclass
import fcntl
from pathlib import Path
import re
from time import monotonic, sleep
from urllib.robotparser import RobotFileParser

from bs4 import BeautifulSoup
import feedparser
import requests


HOST = "https://hacks.mozilla.org"
ROBOTS_URL = f"{HOST}/robots.txt"
RSS_URL = f"{HOST}/feed/"
TERMS_URL = "https://www.mozilla.org/en-US/about/legal/terms/mozilla/"
LICENSE_URL = "https://creativecommons.org/licenses/by-sa/3.0/"
USER_AGENT = "KijiOru/1.0 (personal learning; manual requests)"
MIN_DELAY = 10
MAX_RESPONSE_BYTES = 5 * 1024 * 1024
MAX_ARTICLE_BYTES = 24000
REQUEST_LOCK_PATH = Path(__file__).resolve().parent / "data" / ".article-fetch.lock"
# 各記事の本文利用条件と発表日・著者を個別に確認したものだけを登録する。
APPROVED_ARTICLES = {
    f"{HOST}/2026/05/behind-the-scenes-hardening-firefox/": (
        "2026-05-07", "Brian Grinstead, Christian Holler, Frederik Braun",
    ),
    f"{HOST}/2024/05/experimenting-with-local-alt-text-generation-in-firefox-nightly/": (
        "2024-05-31", "Tarek Ziadé",
    ),
    f"{HOST}/2023/11/introducing-llamafile/": ("2023-11-29", "Stephen Hood"),
}


@dataclass(frozen=True)
class Article:
    url: str
    published: str
    author: str
    title: str
    text: str
    license_url: str = LICENSE_URL


def download(session: requests.Session, url: str, content_types: set[str]) -> bytes:
    """許可済みの固定URLへ一度だけ接続し、制限や異常があれば中断する。"""
    if url not in {ROBOTS_URL, RSS_URL, *APPROVED_ARTICLES}:
        raise ValueError("取得許可を確認していないURLです。")
    session.cookies.clear()
    deadline = monotonic() + 35
    with session.get(url, headers={"User-Agent": USER_AGENT}, timeout=(5, 15),
                     stream=True, allow_redirects=False) as response:
        if response.status_code != 200:
            raise ValueError(f"取得に失敗しました（HTTP {response.status_code}）。再試行せず中断します。")
        content_type = response.headers.get("Content-Type", "").split(";")[0].strip().lower()
        if content_type not in content_types:
            raise ValueError("想定した応答形式ではありません。")
        length = response.headers.get("Content-Length", "")
        if length.isdecimal() and int(length) > MAX_RESPONSE_BYTES:
            raise ValueError("応答サイズの上限を超えました。")
        body = bytearray()
        for chunk in response.iter_content(chunk_size=65536):
            body.extend(chunk)
            if len(body) > MAX_RESPONSE_BYTES or monotonic() > deadline:
                raise ValueError("応答サイズまたは処理時間の上限を超えました。")
        if not body:
            raise ValueError("応答が空です。")
        return bytes(body)


def fetch_pages(urls: list[str]) -> list[bytes]:
    """robots.txtを確認した後、同じホストに10秒以上間隔を空けて取得する。"""
    if not urls or len(urls) > 3 or len(set(urls)) != len(urls):
        raise ValueError("許可済みのURLを重複なく1〜3件指定してください。")
    if any(url not in {RSS_URL, *APPROVED_ARTICLES} for url in urls):
        raise ValueError("取得許可を確認していないURLです。")
    # 同時に実行した場合も同じホストへの取得間隔を保つ。
    with REQUEST_LOCK_PATH.open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        lock.seek(0)
        previous = lock.read().strip()
        last_start = float(previous) if previous else None
        with requests.Session() as session:
            session.trust_env = False

            def get(url: str, content_types: set[str], interval: int) -> bytes:
                nonlocal last_start
                if last_start is not None:
                    elapsed = monotonic() - last_start
                    # 再起動などで単調時計がリセットされた場合も間隔を空ける。
                    wait = interval - max(0, elapsed)
                    if wait > 0:
                        sleep(wait)
                last_start = monotonic()
                lock.seek(0)
                lock.truncate()
                lock.write(str(last_start))
                lock.flush()
                return download(session, url, content_types)

            robots_text = get(ROBOTS_URL, {"text/plain"}, MIN_DELAY).decode("utf-8-sig")
            rules = RobotFileParser()
            rules.parse(robots_text.splitlines())
            if any(not rules.can_fetch(USER_AGENT, url) for url in urls):
                raise ValueError("robots.txtで取得が制限されています。")
            # グループに属さないCrawl-delayも含め、明示された待ち時間を守る。
            listed_delays = re.findall(r"(?im)^\s*crawl-delay:\s*(\d+)\s*(?:#.*)?$", robots_text)
            delay = max([MIN_DELAY, rules.crawl_delay(USER_AGENT) or 0, *map(int, listed_delays)])
            if delay > 60:
                raise ValueError("アクセス間隔の制限が長いため、取得を見合わせます。")
            pages = []
            for url in urls:
                types = {"application/rss+xml", "application/xml", "text/xml"} if url == RSS_URL else {"text/html"}
                pages.append(get(url, types, delay))
            return pages


def extract_article(url: str, html: bytes) -> Article:
    """記事本文だけを取り出す。ライセンス表示や本文が確認できない場合は中断する。"""
    if url not in APPROVED_ARTICLES:
        raise ValueError("取得許可を確認していない記事です。")
    soup = BeautifulSoup(html, "html.parser")
    license_links = soup.find_all("a", href=True)
    if not any(link["href"].rstrip("/") in {LICENSE_URL.rstrip("/"), LICENSE_URL.replace("https://", "http://").rstrip("/")} for link in license_links):
        raise ValueError("記事のCC BY-SAライセンス表示を確認できません。")
    title = soup.select_one("h1.post__title")
    body = soup.select_one("article.post")
    if title is None or body is None:
        raise ValueError("記事の見出し・本文を確認できません。")
    # 本文中の埋め込み、コード例、表、画像、広告などを除き、説明文だけを残す。
    for unwanted in body.select("script, style, nav, aside, footer, form, iframe, figure, video, audio, pre, table, .advertisement, .ad, .social-share, .about"):
        unwanted.decompose()
    blocks = body.select("p, h2, h3, h4, li")
    text = "\n".join(block.get_text(" ", strip=True) for block in blocks if block.find_parent("li") is None)
    text = "\n".join(line.strip() for line in text.splitlines() if line.strip())
    if len(text) < 100 or len(text.encode("utf-8")) > MAX_ARTICLE_BYTES:
        raise ValueError("本文が空、短すぎる、または要約用の長さ上限を超えています。")
    published, author = APPROVED_ARTICLES[url]
    return Article(url, published, author, title.get_text(" ", strip=True), text)


def fetch_articles(urls: list[str]) -> list[Article]:
    pages = fetch_pages(urls)
    return [extract_article(url, html) for url, html in zip(urls, pages)]


def inspect_rss(payload: bytes) -> dict[str, int]:
    """本文・概要が含まれる件数だけを確認し、RSS由来の本文は保存しない。"""
    xml = payload.decode("utf-8-sig").upper()
    if "\x00" in xml or "<!DOCTYPE" in xml or "<!ENTITY" in xml:
        raise ValueError("安全のためDTDや外部実体を含むRSSは扱いません。")
    feed = feedparser.parse(payload, resolve_relative_uris=False)
    if feed.bozo or not feed.version.startswith("rss"):
        raise ValueError("RSS形式が正しくありません。")
    return {
        "記事数": len(feed.entries),
        "概要あり": sum(bool(entry.get("summary")) for entry in feed.entries),
        "本文用フィールドあり": sum(bool(entry.get("content")) for entry in feed.entries),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rss-info", action="store_true", required=True, help="Mozillaの公式RSSの概要・本文フィールドを確認")
    parser.parse_args()
    try:
        print(inspect_rss(fetch_pages([RSS_URL])[0]))
    except (OSError, UnicodeError, ValueError, requests.RequestException) as error:
        print(f"取得を中断しました。{error}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
