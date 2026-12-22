import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock, patch

from summarize_news import MODEL, MAX_INPUT_BYTES, read_fact_notes, save_draft, summarize_locally, validate_summary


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
        expected = {"title": "日本語タイトル", "summary": "日本語の確認用要約です。"}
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
        for invalid in ({"title": "=1+1", "summary": "要約"}, {"title": "題", "summary": "x" * 221}, {"title": "題", "summary": "要約", "url": "x"}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                validate_summary(invalid)

    def test_saved_draft_is_unreviewed_and_does_not_touch_news(self):
        with TemporaryDirectory() as folder:
            news = Path(folder) / "news.csv"
            news.write_bytes(b"unchanged")
            target = Path(folder) / "summary_draft.json"
            with patch("summarize_news.DRAFT_PATH", target):
                save_draft({"title": "題", "summary": "要約"}, 1.2)
            self.assertEqual(json.loads(target.read_text())["review_status"], "未確認")
            self.assertEqual(news.read_bytes(), b"unchanged")


if __name__ == "__main__":
    unittest.main()
