import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from contextlib import contextmanager
from unittest.mock import MagicMock, patch

from fetch_article import APPROVED_ARTICLES, CHROME_HOST, SITES, Article
from summarize_news import MODEL, MAX_INPUT_BYTES, check_numbers, read_fact_notes, save_draft, summarize_articles, summarize_locally, summarize_with_cli, validate_summary


def sample_summary():
    return {"title": "日本語タイトル", "summary": "日本語の確認用要約です。",
            "points": ["ポイント1", "ポイント2", "ポイント3"],
            "numbers": [{"value": "271", "context": "報告された件数"}]}


@contextmanager
def mock_cli():
    with patch("summarize_news.Path.is_file", return_value=True), patch("summarize_news.subprocess.run") as run:
        run.return_value.stdout = "\x1b[K" + json.dumps(sample_summary())
        yield run


class SummaryTests(unittest.TestCase):
    def test_input_limits_and_format(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "notes.txt"
            path.write_text("A verified fact.", encoding="utf-8")
            self.assertEqual(read_fact_notes(path), "A verified fact.")
            path.write_bytes(b"x" * (MAX_INPUT_BYTES + 1))
            with self.assertRaisesRegex(ValueError, "長すぎ"):
                read_fact_notes(path)
            path.write_text("  ", encoding="utf-8")
            with self.assertRaises(ValueError):
                read_fact_notes(path)

    def test_local_request_has_no_proxy_redirect_or_tools(self):
        expected = sample_summary()
        response = MagicMock()
        response.__enter__.return_value = response
        response.status_code = 200
        response.iter_content.return_value = [json.dumps({
            "model": MODEL, "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(expected)}}]
        }).encode("utf-8")]
        with patch("summarize_news.requests.Session") as session_factory:
            session = session_factory.return_value.__enter__.return_value
            session.post.return_value = response
            result, duration = summarize_locally("Verified facts", "test-local-token", 12340)
            self.assertEqual(result, expected)
            self.assertGreaterEqual(duration, 0)
            self.assertFalse(session.trust_env)
            self.assertEqual(session.post.call_args.args[0], "http://127.0.0.1:12340/v1/chat/completions")
            self.assertFalse(session.post.call_args.kwargs["allow_redirects"])
            self.assertNotIn("tools", session.post.call_args.kwargs["json"])
            self.assertEqual(session.post.call_args.kwargs["headers"], {"Authorization": "Bearer test-local-token"})
            response.status_code = 302
            with self.assertRaisesRegex(ValueError, "302"):
                summarize_locally("Verified facts", "test-local-token")
            response.status_code = 200
            response.iter_content.return_value = [b'{"model":"other","choices":[{"finish_reason":"stop"}]}']
            with self.assertRaisesRegex(ValueError, "モデル"):
                summarize_locally("Verified facts", "test-local-token")

    def test_missing_token_and_unsafe_generated_text(self):
        with patch("summarize_news.requests.Session") as session:
            with self.assertRaises(ValueError):
                summarize_locally("Verified facts", "")
            session.assert_not_called()
        for invalid in ({**sample_summary(), "title": "=1+1"}, {**sample_summary(), "summary": "x" * 221}, {**sample_summary(), "url": "x"}, {**sample_summary(), "points": ["同一"] * 3}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                validate_summary(invalid)

    def test_saved_draft_is_unreviewed_and_does_not_touch_news(self):
        with TemporaryDirectory() as folder:
            news = Path(folder) / "news.csv"
            news.write_bytes(b"unchanged")
            target = Path(folder) / "summary_draft.json"
            with patch("summarize_news.DRAFT_PATH", target):
                save_draft(sample_summary(), 1.2, "271 bugs")
            self.assertEqual(json.loads(target.read_text())["review_status"], "未確認")
            self.assertEqual(news.read_bytes(), b"unchanged")

    def test_cli_uses_existing_local_model_without_shell_or_catalog(self):
        with mock_cli() as run:
            result, elapsed = summarize_with_cli("Public article")
            self.assertEqual(result, sample_summary())
            self.assertGreaterEqual(elapsed, 0)
            args = run.call_args.args[0]
            self.assertEqual(args[1:3], ["chat", MODEL])
            self.assertIn("--dont-fetch-catalog", args)
            self.assertFalse(run.call_args.kwargs.get("shell", False))

    def test_number_check_does_not_accept_partial_numbers(self):
        numbers = [{"value": "27", "context": "件数"}, {"value": "271", "context": "件数"}]
        self.assertEqual([n["literal_match"] for n in check_numbers(numbers, "271 bugs")], [False, True])

    def test_three_points_and_number_draft_keeps_attribution(self):
        url = next(iter(APPROVED_ARTICLES))
        article = Article(url, "2026-05-07", "Author", "Title", "271 bugs were found.")
        with TemporaryDirectory() as folder:
            target = Path(folder) / "draft.csv"
            source = Path(folder) / "source.json"
            news = Path(folder) / "news.csv"
            news.write_bytes(b"public")
            with patch("summarize_news.fetch_articles", return_value=[article]), patch("summarize_news.summarize_locally", return_value=(sample_summary(), 1.0)), patch("summarize_news.ARTICLE_DRAFT_PATH", target), patch("summarize_news.ARTICLE_SOURCE_PATH", source):
                summarize_articles([url], "test-local-token")
                with target.open(encoding="utf-8-sig", newline="") as file:
                    row = next(csv.DictReader(file))
                self.assertEqual(row["確認状況"], "未確認")
                self.assertEqual(row["原文著者"], "Author")
                self.assertEqual(row["公式URL"], url)
                self.assertEqual(row["重要ポイント3"], "ポイント3")
                self.assertTrue(json.loads(row["重要な数値・条件"])[0]["literal_match"])
                self.assertTrue(source.is_file())
                self.assertEqual(news.read_bytes(), b"public")
                before = target.read_bytes()
                with patch("summarize_news.summarize_locally", side_effect=ValueError("invalid")), self.assertRaises(ValueError):
                    summarize_articles([url], "test-local-token")
                self.assertEqual(target.read_bytes(), before)

    def test_separate_article_output_preserves_existing_csv_and_sources(self):
        site = SITES[CHROME_HOST]
        url = f"{CHROME_HOST}/blog/gemini-nano-cpu-support"
        article = Article(url, "2025-10-01", "Author", "Title", "271 devices.", site.license_url, site.company)
        with TemporaryDirectory() as folder:
            base = Path(folder)
            existing = [base / "article_summaries.csv", base / "article_sources.json", base / "news.csv"]
            for path in existing:
                path.write_bytes(b"existing")
            retest = base / ".article-retest"
            with patch("summarize_news.fetch_articles", return_value=[article]), patch("summarize_news.summarize_with_cli", return_value=(sample_summary(), 1.0)), patch("summarize_news.ARTICLE_DRAFT_PATH", existing[0]), patch("summarize_news.ARTICLE_SOURCE_PATH", existing[1]):
                summarize_articles([url], None, local_cli=True, output_dir=retest)
            self.assertTrue(all(path.read_bytes() == b"existing" for path in existing))
            with (retest / existing[0].name).open(encoding="utf-8-sig", newline="") as file:
                row = next(csv.DictReader(file))
            self.assertEqual(row["企業"], "Google")
            self.assertEqual(row["公式URL"], url)
            self.assertEqual(json.loads(row["重要な数値・条件"])[0]["value"], "271")
            self.assertTrue((retest / existing[1].name).is_file())


if __name__ == "__main__":
    unittest.main()
