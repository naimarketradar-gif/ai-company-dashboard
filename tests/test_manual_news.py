from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import pandas as pd

from manual_news import MANUAL_COLUMNS, save_manual_candidate, validate_candidate
from news_data import NEWS_COLUMNS


class ManualNewsTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.published = root / "news.csv"
        self.candidates = root / "manual_candidates.csv"
        rows = [["OpenAI", "2026-12-18", "AIモデル", "テスト", "要約", "https://openai.com/index/test-existing/"]]
        pd.DataFrame(rows, columns=NEWS_COLUMNS).to_csv(self.published, index=False)

    def test_manual_candidates_are_saved_once(self):
        before = self.published.read_bytes()
        self.assertEqual(save_manual_candidate(
            "OpenAI", "2026-12-18", "公開済み", "https://openai.com/index/test-existing",
            self.published, self.candidates,
        ), (False, 0))
        self.assertFalse(self.candidates.exists())
        self.assertEqual(save_manual_candidate(
            "Google DeepMind", "2026-12-18", "手動確認したテスト記事",
            "https://deepmind.google/blog/test-new/", self.published, self.candidates,
        ), (True, 1))
        saved = self.candidates.read_bytes()
        self.assertEqual(save_manual_candidate(
            "Google DeepMind", "2026-12-18", "別の入力", "https://deepmind.google/blog/test-new",
            self.published, self.candidates,
        ), (False, 1))
        self.assertEqual(saved, self.candidates.read_bytes())
        self.assertEqual(self.published.read_bytes(), before)
        rows = pd.read_csv(self.candidates, dtype=str)
        self.assertEqual(rows.columns.tolist(), MANUAL_COLUMNS)
        self.assertEqual(rows.iloc[0]["日本語タイトル"], "手動確認したテスト記事")

    def test_wrong_url_date_and_formula_are_rejected(self):
        correct = ["OpenAI", "2026-12-18", "テスト記事", "https://openai.com/index/test-new/"]
        invalid = [
            ["未登録企業", *correct[1:]],
            [correct[0], "2026-02-30", *correct[2:]],
            [correct[0], "20261218", *correct[2:]],
            [*correct[:2], "", correct[3]],
            [*correct[:2], "=1+1", correct[3]],
            [*correct[:2], "\ufeff=1+1", correct[3]],
            [*correct[:3], "https://openai.com.example.org/index/test/"],
            [*correct[:3], "https://openai.com/index/test/?redirect=x"],
        ]
        for row in invalid:
            with self.subTest(row=row), self.assertRaises(ValueError):
                validate_candidate(*row)

    def test_invalid_csv_is_preserved(self):
        self.candidates.write_text("不正な列\n以前の内容\n", encoding="utf-8")
        before = self.candidates.read_bytes()
        published_before = self.published.read_bytes()
        with self.assertRaises(ValueError):
            save_manual_candidate(
                "NVIDIA", "2026-12-18", "テスト", "https://blogs.nvidia.com/blog/test/",
                self.published, self.candidates,
            )
        self.assertEqual(self.candidates.read_bytes(), before)
        with self.assertRaises(ValueError):
            save_manual_candidate(
                "NVIDIA", "2026-12-18", "テスト", "https://blogs.nvidia.com/blog/test/",
                self.published, self.published,
            )
        self.assertEqual(self.published.read_bytes(), published_before)


if __name__ == "__main__":
    unittest.main()
