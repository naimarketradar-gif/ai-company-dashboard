import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from news_data import IMPORTANCE_COLUMN, MAX_KEYWORD_LENGTH, NEWS_COLUMNS, filter_news, is_valid_url, load_news, sort_news


# テスト専用の架空データ。実際のdata/news.csvには追加しない。
TEST_ROWS = [
    ["OpenAI", "2026-01-01", "AIモデル", "テスト GPT-1", "推論", "https://openai.com/index/test-old/"],
    ["NVIDIA", "2026-03-01", "AIインフラ", "テスト GPU", "学習", "https://nvidianews.nvidia.com/news/test-gpu"],
    ["OpenAI", "2026-02-01", "AIモデル", "テスト GPT-2", "コーディング", "https://openai.com/index/test-new/"],
]


class NewsDataTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "news.csv"

    def write_csv(self, rows, columns=NEWS_COLUMNS):
        with self.path.open("w", encoding="utf-8-sig", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(columns)
            writer.writerows(rows)

    def test_read_sort_and_count(self):
        self.write_csv(TEST_ROWS)
        news, messages = load_news(self.path)

        self.assertEqual(messages, [])
        self.assertEqual(len(news), 3)
        self.assertEqual(news["企業"].nunique(), 2)
        self.assertEqual(news["日本語タイトル"].tolist(), ["テスト GPU", "テスト GPT-2", "テスト GPT-1"])
        self.assertTrue(news["発表日"].is_monotonic_decreasing)

    def test_company_and_category_filters(self):
        self.write_csv(TEST_ROWS)
        news, _ = load_news(self.path)

        self.assertEqual(len(filter_news(news, company="OpenAI")), 2)
        self.assertEqual(len(filter_news(news, category="AIインフラ")), 1)
        self.assertTrue(filter_news(news, company="OpenAI", category="AIインフラ").empty)
        self.assertEqual(len(filter_news(news, company="OpenAI", category="AIモデル", keyword="推論")), 1)

    def test_keywords_and_special_characters(self):
        self.write_csv(TEST_ROWS)
        news, _ = load_news(self.path)

        self.assertEqual(len(filter_news(news, keyword="gpt")), 2)
        self.assertEqual(len(filter_news(news, keyword="推論")), 1)
        self.assertEqual(len(filter_news(news, keyword="GPT コーディング")), 1)
        self.assertEqual(len(filter_news(news, keyword="GPT-2")), 1)
        self.assertEqual(len(filter_news(news, keyword="   ")), 3)
        self.assertTrue(filter_news(news, keyword="[").empty)
        self.assertTrue(filter_news(news, keyword=".*").empty)

    def test_invalid_rows_and_whitespace(self):
        good = [" OpenAI ", "2026-01-01", "AIモデル", "テスト", "要約", "https://openai.com/index/test/"]
        bad_date = [*good[:1], "2026-02-30", *good[2:]]
        bad_format = [*good[:1], "2026/01/01", *good[2:]]
        missing_summary = [*good[:4], " ", *good[5:]]
        bad_url = [*good[:5], "javascript:alert(1)"]
        bad_port = [*good[:5], "https://openai.com:not-a-port/index/test/"]
        self.write_csv([good, bad_date, bad_format, missing_summary, bad_url, bad_port])

        news, messages = load_news(self.path)
        self.assertEqual(len(news), 1)
        self.assertEqual(news.iloc[0]["企業"], "OpenAI")
        self.assertIn("5件", messages[0])

    def test_old_csv_original_title_is_ignored(self):
        self.write_csv([TEST_ROWS[0] + ["旧形式の原文タイトル"]], NEWS_COLUMNS + ["原文タイトル"])
        news, messages = load_news(self.path)
        self.assertEqual(messages, [])
        self.assertNotIn("原文タイトル", news.columns)
        self.assertTrue(filter_news(news, keyword="旧形式の原文タイトル").empty)
        self.assertEqual(news.iloc[0][IMPORTANCE_COLUMN], "")

    def test_importance_and_private_columns(self):
        columns = [*NEWS_COLUMNS, IMPORTANCE_COLUMN, "考察"]
        self.write_csv([
            TEST_ROWS[0] + ["5", "個人用メモ"],
            TEST_ROWS[1] + ["6", ""],
            TEST_ROWS[2] + ["2.5", ""],
            TEST_ROWS[1] + ["", ""],
        ], columns)
        news, messages = load_news(self.path)
        self.assertEqual(news[IMPORTANCE_COLUMN].tolist(), ["", "5"])
        self.assertNotIn("考察", news.columns)
        self.assertIn("2件", messages[0])

    def test_importance_filter_and_sort(self):
        newer_unrated = ["OpenAI", "2026-04-01", "AIモデル", "未設定", "推論", "https://openai.com/index/test-unrated/"]
        self.write_csv([
            TEST_ROWS[0] + ["5"],
            TEST_ROWS[1] + ["2"],
            TEST_ROWS[2] + ["5"],
            newer_unrated + [""],
        ], [*NEWS_COLUMNS, IMPORTANCE_COLUMN])
        news, messages = load_news(self.path)
        self.assertEqual(messages, [])
        self.assertEqual(len(filter_news(news, importance="5")), 2)
        self.assertEqual(len(filter_news(news, company="OpenAI", category="AIモデル", keyword="コーディング", importance="5")), 1)
        self.assertEqual(len(filter_news(news, importance="")), 1)
        self.assertTrue(filter_news(news, importance="1").empty)
        self.assertEqual(sort_news(news, by_importance=True)["日本語タイトル"].tolist(), [
            "テスト GPT-2", "テスト GPT-1", "テスト GPU", "未設定",
        ])
        self.assertEqual(sort_news(sort_news(news, by_importance=True))["日本語タイトル"].tolist(), [
            "未設定", "テスト GPU", "テスト GPT-2", "テスト GPT-1",
        ])

    def test_only_company_official_article_urls_are_allowed(self):
        good_urls = [
            ("https://openai.com/index/test-page/", "OpenAI"),
            ("https://www.anthropic.com/news/test-page", "Anthropic"),
            ("https://nvidianews.nvidia.com/news/test-page", "NVIDIA"),
            ("https://blogs.nvidia.com/blog/test-page/", "NVIDIA"),
            ("https://www.anthropic.com/conjectures", "Anthropic"),
            ("https://deepmind.google/blog/test-page/", "Google DeepMind"),
            ("https://blog.google/innovation-and-ai/models-and-research/gemini-models/test-page/", "Google DeepMind"),
        ]
        for url, company in good_urls:
            with self.subTest(url=url):
                self.assertTrue(is_valid_url(url, company))

        # 不正なリンク、偽装ドメイン、別企業のURL、URLの紛らわしい構造を除外する。
        bad_urls = [
            ("http://openai.com/index/test/", "OpenAI"),
            ("https://openai.com.example.com/index/test/", "OpenAI"),
            ("https://openai.com@example.com/index/test/", "OpenAI"),
            ("https://evil@openai.com/index/test/", "OpenAI"),
            ("https://openai.com:443/index/test/", "OpenAI"),
            ("https://openai.com/index/../test/", "OpenAI"),
            ("https://openai.com/index/%2e%2e/", "OpenAI"),
            ("https://openai.com/index/test/?next=https://example.com", "OpenAI"),
            ("https://openai.com/index/test/#fragment", "OpenAI"),
            ("https://openai.com/not-an-article", "OpenAI"),
            ("https://openai.com/index/test\\evil/", "OpenAI"),
            ("javascript:alert(1)", "OpenAI"),
            ("https://www.anthropic.com/news/test", "OpenAI"),
            ("https://example.com/news/test", "未登録企業"),
            ("https://openai.com/index/test/\n", "OpenAI"),
            ("https://blogs.nvidia.com.example.com/blog/test-page/", "NVIDIA"),
            ("https://www.anthropic.com/conjectures/other", "Anthropic"),
            ("https://www.anthropic.com/conjectures?redirect=https://example.com", "Anthropic"),
            ("https://blogs.nvidia.com/blog/test-page/?", "NVIDIA"),
            ("https://deepmind.google/blog/test-page/#", "Google DeepMind"),
            ("https://blog.google/innovation-and-ai/models-and-research/gemini-models/test-page/", "NVIDIA"),
            ("https://blog.google.evil.example/innovation-and-ai/models-and-research/gemini-models/test-page/", "Google DeepMind"),
            ("https://blog.google/innovation-and-ai/models-and-research/gemini-models/%2e%2e/", "Google DeepMind"),
            ("https://blog.google/products/test-page/", "Google DeepMind"),
        ]
        for url, company in bad_urls:
            with self.subTest(url=url, company=company):
                self.assertFalse(is_valid_url(url, company))

    def test_bad_official_links_are_excluded(self):
        self.write_csv([TEST_ROWS[0], [*TEST_ROWS[1][:5], "https://example.com/fake"]])
        news, messages = load_news(self.path)
        self.assertEqual(len(news), 1)
        self.assertIn("1件", messages[0])

    def test_search_length_is_limited(self):
        self.write_csv(TEST_ROWS)
        news, _ = load_news(self.path)
        self.assertEqual(len(filter_news(news, keyword="GPT" + " " * MAX_KEYWORD_LENGTH + "見つからない")), 2)

    def test_header_only(self):
        self.write_csv([])
        news, messages = load_news(self.path)
        self.assertTrue(news.empty)
        self.assertEqual(messages, [])

    def test_empty_file(self):
        self.path.touch()
        news, messages = load_news(self.path)
        self.assertTrue(news.empty)
        self.assertTrue(messages)

    def test_missing_file(self):
        news, messages = load_news(self.path)
        self.assertTrue(news.empty)
        self.assertTrue(messages)

    def test_missing_columns(self):
        self.write_csv([["企業A"]], ["企業"])
        news, messages = load_news(self.path)
        self.assertTrue(news.empty)
        self.assertIn("公式URL", messages[0])

    def test_malformed_csv(self):
        self.path.write_text(",".join(NEWS_COLUMNS) + '\n"閉じていない引用符', encoding="utf-8")
        news, messages = load_news(self.path)
        self.assertTrue(news.empty)
        self.assertTrue(messages)

    def test_wrong_number_of_columns(self):
        self.write_csv([TEST_ROWS[0] + ["余分な列"]])
        news, messages = load_news(self.path)
        self.assertTrue(news.empty)
        self.assertTrue(messages)

    def test_invalid_encoding(self):
        self.path.write_bytes(b"\xff\xff\xff")
        news, messages = load_news(self.path)
        self.assertTrue(news.empty)
        self.assertTrue(messages)


if __name__ == "__main__":
    unittest.main()
