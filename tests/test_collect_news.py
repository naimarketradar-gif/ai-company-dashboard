from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock, patch
from xml.sax.saxutils import escape

import pandas as pd
import requests

from collect_news import (
    CANDIDATE_COLUMNS,
    MAX_ARTICLES,
    MAX_FEED_BYTES,
    NVIDIA_RSS_URL,
    RSS_URL,
    fetch_rss,
    main,
    parse_rss,
    save_candidates,
)
from news_data import NEWS_COLUMNS


def rss_item(title, link, published="Fri, 18 Dec 2026 09:00:00 +0900"):
    date = f"<pubDate>{published}</pubDate>" if published else ""
    return f"<item><title>{escape(title)}</title><link>{escape(link)}</link>{date}<description>本文</description></item>"


def rss_feed(items):
    return ("<rss version='2.0'><channel><title>テストRSS</title>"
            + "".join(items) + "</channel></rss>").encode("utf-8")


class CollectionTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.published = Path(temp.name) / "news.csv"
        self.candidates = Path(temp.name) / "rss_candidates.csv"
        existing = [
            ["OpenAI", "2026-12-18", "AIモデル", "既存の見出し", "既存の要約",
             "https://openai.com/index/test-existing"],
        ]
        pd.DataFrame(existing, columns=NEWS_COLUMNS).to_csv(self.published, index=False)

    def test_parse_dates_urls_and_formula_protection(self):
        rows = parse_rss(rss_feed([
            rss_item("古い候補", "https://openai.com/index/test-old", "Thu, 17 Dec 2026 03:00:00 GMT"),
            rss_item("=1+1", "https://openai.com/index/test-new/"),
            rss_item("重複", "https://openai.com/index/test-new"),
            rss_item("偽装サイト", "https://openai.com.example.org/index/test/"),
            rss_item("クエリ", "https://openai.com/index/test/?next=other"),
            rss_item("日時なし", "https://openai.com/index/test-no-date/", None),
            rss_item("不正日付", "https://openai.com/index/test-date/", "Fri, 31 Feb 2026 00:00:00 GMT"),
        ]))
        self.assertEqual(rows.columns.tolist(), CANDIDATE_COLUMNS)
        self.assertEqual(rows["公式URL"].tolist(), [
            "https://openai.com/index/test-new/", "https://openai.com/index/test-old/",
        ])
        self.assertEqual(rows.iloc[0]["公開日時（UTC）"], "2026-12-18T00:00:00+00:00")
        self.assertEqual(rows.iloc[0]["原文タイトル"], "'=1+1")
        self.assertNotIn("description", rows.columns)

    def test_limit_is_applied_after_sorting_and_deduplication(self):
        rows = parse_rss(rss_feed([
            rss_item(f"候補{i}", f"https://openai.com/index/test-{i}/",
                     f"Sun, 20 Dec 2026 01:{i:02d}:00 GMT")
            for i in range(MAX_ARTICLES + 5)
        ]))
        self.assertEqual(len(rows), MAX_ARTICLES)
        self.assertEqual(rows.iloc[0]["原文タイトル"], f"候補{MAX_ARTICLES + 4}")
        self.assertEqual(rows.iloc[-1]["原文タイトル"], "候補5")

    def test_adding_candidates_twice_preserves_existing_csv(self):
        before = self.published.read_bytes()
        first = parse_rss(rss_feed([
            rss_item("公開済み", "https://openai.com/index/test-existing/"),
            rss_item("新規1", "https://openai.com/index/test-first/"),
        ]))
        self.assertEqual(save_candidates(first, self.published, self.candidates), (1, 1))
        saved = self.candidates.read_bytes()

        self.assertEqual(save_candidates(first, self.published, self.candidates), (0, 1))
        self.assertEqual(self.candidates.read_bytes(), saved)

        second = parse_rss(rss_feed([
            rss_item("新規1", "https://openai.com/index/test-first"),
            rss_item("新規2", "https://openai.com/index/test-second"),
        ]))
        self.assertEqual(save_candidates(second, self.published, self.candidates), (1, 2))
        self.assertEqual(self.published.read_bytes(), before)
        rows = pd.read_csv(self.candidates, dtype=str)
        self.assertEqual(rows["原文タイトル"].tolist(), ["新規1", "新規2"])

    def test_malformed_data_is_not_replaced(self):
        articles = parse_rss(rss_feed([rss_item("候補", "https://openai.com/index/test/")]))
        self.candidates.write_text("異なる列\n以前のデータ\n", encoding="utf-8")
        before = self.candidates.read_bytes()
        with self.assertRaises(ValueError):
            save_candidates(articles, self.published, self.candidates)
        self.assertEqual(self.candidates.read_bytes(), before)
        published_before = self.published.read_bytes()
        with self.assertRaises(ValueError):
            save_candidates(articles, self.published, self.published)
        self.assertEqual(self.published.read_bytes(), published_before)
        self.published.write_text("企業\nOpenAI\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            save_candidates(articles, self.published, self.candidates)
        self.assertEqual(self.candidates.read_bytes(), before)

    def test_invalid_xml_is_rejected(self):
        for invalid in (b"<html>Forbidden</html>", b"<rss>", b"<!DOCTYPE rss><rss/>"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                parse_rss(invalid)

    def test_feed_request_stops_on_rate_limit_or_redirect(self):
        response = MagicMock()
        response.__enter__.return_value = response
        for code in (302, 403, 429):
            response.status_code = code
            with self.subTest(code=code), patch("collect_news.RSS_AUTO_FETCH_ENABLED", True), patch("collect_news.requests.get", return_value=response) as request:
                with self.assertRaisesRegex(ValueError, str(code)):
                    fetch_rss()
                request.assert_called_once()
                self.assertEqual(request.call_args.args[0], RSS_URL)
                self.assertFalse(request.call_args.kwargs["allow_redirects"])

    def test_nvidia_uses_its_official_endpoint_and_deduplicates(self):
        url = "https://nvidianews.nvidia.com/news/test-gpu"
        payload = rss_feed([
            rss_item("NVIDIA候補", url),
            rss_item("重複", url + "/"),
            rss_item("別企業", "https://openai.com/index/test/"),
        ])
        response = MagicMock()
        response.__enter__.return_value = response
        response.status_code = 200
        response.headers = {"Content-Type": "text/xml"}
        response.iter_content.return_value = [payload]
        with patch("collect_news.NVIDIA_AUTO_FETCH_ENABLED", True), patch("collect_news.requests.get", return_value=response) as request:
            self.assertEqual(fetch_rss("NVIDIA"), payload)
            self.assertEqual(request.call_args.args[0], NVIDIA_RSS_URL)
        rows = parse_rss(payload, "NVIDIA")
        self.assertEqual(rows["公式URL"].tolist(), [url])
        self.assertEqual(rows["企業"].tolist(), ["NVIDIA"])
        self.assertEqual(save_candidates(rows, self.published, self.candidates, "NVIDIA"), (1, 1))
        changed = parse_rss(rss_feed([rss_item("同一記事", url + "/")]), "NVIDIA")
        self.assertEqual(save_candidates(changed, self.published, self.candidates, "NVIDIA"), (0, 1))
        with self.assertRaises(ValueError):
            save_candidates(rows, self.published, self.candidates)

    def test_feed_with_no_valid_entries_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "全記事"):
            parse_rss(rss_feed([rss_item("偽装", "https://example.org/news/test")]), "NVIDIA")

    def test_incomplete_and_oversized_responses_are_rejected(self):
        response = MagicMock()
        response.__enter__.return_value = response
        response.status_code = 200
        with patch("collect_news.NVIDIA_AUTO_FETCH_ENABLED", True), patch("collect_news.requests.get", return_value=response):
            response.headers = {"Content-Type": "text/html"}
            with self.assertRaisesRegex(ValueError, "XML"):
                fetch_rss("NVIDIA")
            response.headers = {"Content-Type": "text/xml", "Content-Length": str(MAX_FEED_BYTES + 1)}
            with self.assertRaisesRegex(ValueError, "サイズ"):
                fetch_rss("NVIDIA")
            response.headers = {"Content-Type": "text/xml"}
            response.iter_content.return_value = []
            with self.assertRaisesRegex(ValueError, "空"):
                fetch_rss("NVIDIA")
            response.iter_content.return_value = [b"x"]
            with patch("collect_news.monotonic", side_effect=[0, 46]), self.assertRaisesRegex(ValueError, "時間"):
                fetch_rss("NVIDIA")

    def test_network_failure_does_not_save_candidates(self):
        with patch("collect_news.NVIDIA_AUTO_FETCH_ENABLED", True), patch("collect_news.fetch_rss", side_effect=requests.Timeout), patch("collect_news.save_candidates") as save:
            self.assertEqual(main("NVIDIA"), 1)
            save.assert_not_called()

    def test_invalid_candidate_timestamp_does_not_replace_csv(self):
        row = ["NVIDIA", "2026-12-18", "候補", "https://blogs.nvidia.com/blog/test/"]
        pd.DataFrame([row], columns=CANDIDATE_COLUMNS).to_csv(self.candidates, index=False)
        before = self.candidates.read_bytes()
        candidates = parse_rss(rss_feed([rss_item("候補", "https://blogs.nvidia.com/blog/test-new/")]), "NVIDIA")
        with self.assertRaises(ValueError):
            save_candidates(candidates, self.published, self.candidates, "NVIDIA")
        self.assertEqual(self.candidates.read_bytes(), before)

    def test_rss_is_paused_without_network_or_csv_writes(self):
        with patch("collect_news.requests.get") as request, patch("collect_news.save_candidates") as save:
            for company in ("OpenAI", "NVIDIA"):
                self.assertEqual(main(company), 0)
                with self.assertRaisesRegex(ValueError, "停止中"):
                    fetch_rss(company)
            request.assert_not_called()
            save.assert_not_called()


if __name__ == "__main__":
    unittest.main()
