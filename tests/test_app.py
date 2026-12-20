from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import pandas as pd
from streamlit.testing.v1 import AppTest

from app import CONTACT_URL, escape_markdown
from news_data import IMPORTANCE_COLUMN, MAX_KEYWORD_LENGTH, NEWS_COLUMNS, load_news


APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


class AppTests(unittest.TestCase):
    def setUp(self):
        # 画面テスト専用のデータを一時ファイルに保存する。
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "news.csv"
        rows = [
            ["OpenAI", "2026-01-01", "AIモデル", "テストモデル", "推論のテスト要約", "https://openai.com/index/test-model/"],
            ["NVIDIA", "2026-02-01", "AIインフラ", "テスト基盤", "学習のテスト要約", "https://nvidianews.nvidia.com/news/test-gpu"],
        ]
        pd.DataFrame(rows, columns=NEWS_COLUMNS).to_csv(self.path, index=False)

    def test_initial_screen_and_links(self):
        with patch("news_data.load_news", return_value=load_news(self.path)):
            app = AppTest.from_file(APP_PATH).run()

        self.assertFalse(app.exception)
        self.assertEqual(app.title[0].value, "KijiOru")
        self.assertEqual([metric.value for metric in app.metric], ["2 件", "2 社"])
        self.assertEqual([heading.value for heading in app.subheader[1:]], ["テスト基盤", "テストモデル"])
        self.assertIn("学習のテスト要約", [item.value for item in app.markdown])
        self.assertEqual([link.proto.url for link in app.get("link_button")], ["https://nvidianews.nvidia.com/news/test-gpu", "https://openai.com/index/test-model/"])
        self.assertEqual(app.text_input[0].proto.max_chars, MAX_KEYWORD_LENGTH)
        self.assertTrue(any("非公式サイト" in item.value for item in app.caption))
        self.assertTrue(any("プライバシーについて" in item.value for item in app.markdown))
        self.assertTrue(any(CONTACT_URL in item.value for item in app.markdown))

    def test_filters_and_no_results(self):
        with patch("news_data.load_news", return_value=load_news(self.path)):
            app = AppTest.from_file(APP_PATH).run()
            app.selectbox[0].select("NVIDIA").run()
            self.assertEqual(len(app.get("link_button")), 1)
            app.selectbox[1].select("AIインフラ").run()
            app.text_input[0].input("学習").run()
            self.assertEqual(len(app.get("link_button")), 1)
            self.assertEqual([metric.value for metric in app.metric], ["2 件", "2 社"])

            app.text_input[0].input("一致しない単語").run()
            self.assertFalse(app.exception)
            self.assertEqual(len(app.get("link_button")), 0)
            self.assertIn("一致するニュースがありません", app.info[0].value)

    def test_deepmind_and_importance_display(self):
        url = "https://blog.google/innovation-and-ai/models-and-research/gemini-models/test-page/"
        rows = [["Google DeepMind", "2026-12-18", "AIモデル", "テスト Gemini", "テスト要約", url, "5", "個人用メモ"]]
        pd.DataFrame(rows, columns=[*NEWS_COLUMNS, IMPORTANCE_COLUMN, "考察"]).to_csv(self.path, index=False)
        with patch("news_data.load_news", return_value=load_news(self.path)):
            app = AppTest.from_file(APP_PATH).run()
            app.selectbox[0].select("Google DeepMind").run()
            app.text_input[0].input("gemini").run()
        self.assertFalse(app.exception)
        self.assertEqual([link.proto.url for link in app.get("link_button")], [url])
        self.assertTrue(any("重要度（編集上の目安） 5/5" in caption.value for caption in app.caption))
        self.assertFalse(any("個人用メモ" in paragraph.value for paragraph in app.markdown))

    def test_importance_filter_and_sort_controls(self):
        rows = [
            ["OpenAI", "2026-01-01", "AIモデル", "重要モデル", "推論", "https://openai.com/index/test-model/", "5"],
            ["NVIDIA", "2026-02-01", "AIインフラ", "新しい基盤", "学習", "https://nvidianews.nvidia.com/news/test-gpu", "3"],
            ["OpenAI", "2026-03-01", "AIモデル", "重要度未設定", "推論", "https://openai.com/index/test-unrated/", ""],
        ]
        pd.DataFrame(rows, columns=[*NEWS_COLUMNS, IMPORTANCE_COLUMN]).to_csv(self.path, index=False)
        with patch("news_data.load_news", return_value=load_news(self.path)):
            app = AppTest.from_file(APP_PATH).run()
            self.assertEqual([item.value for item in app.subheader[1:]], ["重要度未設定", "新しい基盤", "重要モデル"])
            app.selectbox[3].select("重要度の高い順").run()
            self.assertEqual([item.value for item in app.subheader[1:]], ["重要モデル", "新しい基盤", "重要度未設定"])
            self.assertTrue(any("重要度の高い順" in caption.value for caption in app.caption))
            app.selectbox[2].select("5").run()
            self.assertEqual([item.value for item in app.subheader[1:]], ["重要モデル"])
            app.selectbox[0].select("NVIDIA").run()
            self.assertTrue(app.info)
            self.assertEqual(len(app.get("link_button")), 0)
            app.selectbox[0].select(None).run()
            app.selectbox[2].select("").run()
            self.assertEqual([item.value for item in app.subheader[1:]], ["重要度未設定"])
            self.assertEqual([metric.value for metric in app.metric], ["3 件", "2 社"])
        self.assertFalse(app.exception)

    def test_empty_screen(self):
        pd.DataFrame(columns=NEWS_COLUMNS).to_csv(self.path, index=False)
        with patch("news_data.load_news", return_value=load_news(self.path)):
            app = AppTest.from_file(APP_PATH).run()

        self.assertFalse(app.exception)
        self.assertEqual([metric.value for metric in app.metric], ["0 件", "0 社"])
        self.assertIn("表示できるニュースがありません", app.info[0].value)
        self.assertTrue(any(CONTACT_URL in item.value for item in app.markdown))

    def test_invalid_csv_screen(self):
        self.path.write_text("企業\n企業A\n", encoding="utf-8")
        with patch("news_data.load_news", return_value=load_news(self.path)):
            app = AppTest.from_file(APP_PATH).run()

        self.assertFalse(app.exception)
        self.assertTrue(app.warning)
        self.assertEqual([metric.value for metric in app.metric], ["0 件", "0 社"])

    def test_csv_text_is_escaped(self):
        raw = "![外部画像](https://example.com/image.png)<script>test</script>"
        self.assertNotIn("![外部画像]", escape_markdown(raw))
        self.assertNotIn("<script>", escape_markdown(raw))
        rows = [["OpenAI", "2026-01-01", "AIモデル", "テスト", raw, "https://openai.com/index/test/" ]]
        pd.DataFrame(rows, columns=NEWS_COLUMNS).to_csv(self.path, index=False)
        with patch("news_data.load_news", return_value=load_news(self.path)):
            app = AppTest.from_file(APP_PATH).run()
        self.assertFalse(app.exception)
        self.assertIn(escape_markdown(raw), [item.value for item in app.markdown])
        self.assertEqual(len(app.get("link_button")), 1)


if __name__ == "__main__":
    unittest.main()
