from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import pandas as pd

from publish_news import COLUMNS, publish_reviewed_news


class PublishNewsTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.published = Path(folder.name) / "news.csv"
        self.draft = Path(folder.name) / "reviewed.csv"
        self.old = ["OpenAI", "2026-01-01", "AIモデル", "既存記事", "要約", "https://openai.com/index/test/", "5"]
        self.new = ["NVIDIA", "2026-01-02", "AI研究", "確認済み記事", "要約", "https://blogs.nvidia.com/blog/test/", "4"]
        pd.DataFrame([self.old], columns=COLUMNS).to_csv(self.published, index=False)

    def test_reviewed_import_keeps_existing_and_is_idempotent(self):
        duplicate = [*self.old[:5], self.old[5].rstrip("/"), self.old[6]]
        pd.DataFrame([duplicate, self.new, self.new], columns=COLUMNS).to_csv(self.draft, index=False)
        self.assertEqual(publish_reviewed_news(self.draft, self.published), (1, 2))
        saved = self.published.read_bytes()
        self.assertEqual(publish_reviewed_news(self.draft, self.published), (0, 2))
        self.assertEqual(self.published.read_bytes(), saved)
        self.assertEqual(pd.read_csv(self.published, dtype=str).values.tolist(), [self.old, self.new])

    def test_invalid_draft_does_not_change_public_data(self):
        before = self.published.read_bytes()
        for index, bad in ((1, "invalid"), (3, "=1+1"), (5, "https://example.com/blog/test/"), (6, "6")):
            row = self.new.copy()
            row[index] = bad
            pd.DataFrame([row], columns=COLUMNS).to_csv(self.draft, index=False)
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                publish_reviewed_news(self.draft, self.published)
            self.assertEqual(self.published.read_bytes(), before)
        pd.DataFrame([self.new + ["原文"]], columns=COLUMNS + ["原文タイトル"]).to_csv(self.draft, index=False)
        with self.assertRaises(ValueError):
            publish_reviewed_news(self.draft, self.published)
        self.assertEqual(self.published.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
