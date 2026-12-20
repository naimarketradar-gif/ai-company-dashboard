"""ニュースCSVの読み込み、入力チェック、絞り込み、並べ替えを担当する。"""

from pathlib import Path
import re
from urllib.parse import urlsplit

import pandas as pd


REQUIRED_COLUMNS = ["企業", "発表日", "カテゴリ", "日本語タイトル", "日本語要約", "公式URL"]
NEWS_COLUMNS = REQUIRED_COLUMNS.copy()
IMPORTANCE_COLUMN = "重要度"
SEARCH_COLUMNS = ["企業", "カテゴリ", "日本語タイトル", "日本語要約"]
MAX_KEYWORD_LENGTH = 120

# 各企業の公式発表ページだけを許可する。新しい企業を扱うときは出典を確認して追加する。
OFFICIAL_SOURCES = {
    "OpenAI": [("openai.com", "/index/")],
    "Anthropic": [("www.anthropic.com", "/news/")],
    "NVIDIA": [("nvidianews.nvidia.com", "/news/"), ("blogs.nvidia.com", "/blog/")],
    "Google DeepMind": [
        ("deepmind.google", "/blog/"),
        ("blog.google", "/innovation-and-ai/models-and-research/gemini-models/"),
    ],
}
# 公式記事が通常の記事一覧とは別の場所に掲載される場合は、そのURLだけを許可する。
OFFICIAL_ARTICLE_URLS = {
    "Anthropic": {"https://www.anthropic.com/conjectures"},
}


def is_valid_url(url: str, company: str) -> bool:
    """企業に対応する公式サイトの、HTTPS記事URLだけを許可する。"""
    if company not in OFFICIAL_SOURCES:
        return False
    if any(char in url for char in "\\?#") or any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in url):
        return False

    try:
        parsed = urlsplit(url)
        if parsed.scheme != "https":
            return False
        if url in OFFICIAL_ARTICLE_URLS.get(company, set()):
            return True
        return any(
            parsed.netloc.lower() == host
            and parsed.path.startswith(prefix)
            and re.fullmatch(r"[A-Za-z0-9_-]+/?", parsed.path.removeprefix(prefix)) is not None
            for host, prefix in OFFICIAL_SOURCES[company]
        )
    except ValueError:
        return False


def load_news(csv_path: Path) -> tuple[pd.DataFrame, list[str]]:
    """正常なニュースと、画面に表示する入力チェックのメッセージを返す。"""
    empty_news = pd.DataFrame(columns=[*NEWS_COLUMNS, IMPORTANCE_COLUMN])

    try:
        news = pd.read_csv(csv_path, encoding="utf-8-sig", dtype=str, keep_default_na=False)
    except FileNotFoundError:
        return empty_news, ["data/news.csv が見つかりません。ファイルを作成してください。"]
    except pd.errors.EmptyDataError:
        return empty_news, ["CSVが空です。1行目に列名を入力してください。"]
    except (OSError, UnicodeError, pd.errors.ParserError):
        return empty_news, ["CSVを読み込めませんでした。UTF-8の文字コードとCSVの形式を確認してください。"]

    # 列数が合わないCSVでは、pandasが先頭列をインデックスとして解釈することがある。
    if not isinstance(news.index, pd.RangeIndex):
        return empty_news, ["CSVの列数が見出しと一致しません。データを確認してください。"]

    news.columns = news.columns.str.strip()
    if news.columns.duplicated().any():
        return empty_news, ["CSVに同じ名前の列があります。列名を確認してください。"]

    missing = [column for column in REQUIRED_COLUMNS if column not in news.columns]
    if missing:
        return empty_news, [f"CSVに必要な列がありません（{'、'.join(missing)}）。"]

    # 重要度のない従来のCSVにも対応する。その他の追加列は表示しない。
    if IMPORTANCE_COLUMN not in news.columns:
        news[IMPORTANCE_COLUMN] = ""
    news = news[[*NEWS_COLUMNS, IMPORTANCE_COLUMN]].copy()
    if news.empty:
        return empty_news, []
    for column in news.columns:
        news[column] = news[column].fillna("").str.strip()

    # 空欄、存在しない日付、不正なURLがある行は除外する。
    dates = pd.to_datetime(news["発表日"], format="%Y-%m-%d", errors="coerce")
    valid_dates = news["発表日"].str.fullmatch(r"\d{4}-\d{2}-\d{2}") & dates.notna()
    filled = news[REQUIRED_COLUMNS].ne("").all(axis=1)
    valid_urls = news.apply(lambda row: is_valid_url(row["公式URL"], row["企業"]), axis=1).astype(bool)
    valid_importance = news[IMPORTANCE_COLUMN].str.fullmatch(r"[1-5]?")
    valid = filled & valid_dates & valid_urls & valid_importance

    messages = []
    invalid_count = int((~valid).sum())
    if invalid_count:
        messages.append(
            f"{invalid_count}件のデータに必須項目の空欄、日付、公式URL、または重要度の不備があり、"
            "表示から除外しました。data/news.csv を確認してください。"
        )

    news["発表日"] = dates
    news = sort_news(news.loc[valid])
    return news.reset_index(drop=True), messages


def filter_news(
    news: pd.DataFrame,
    company: str | None = None,
    category: str | None = None,
    keyword: str = "",
    importance: str | None = None,
) -> pd.DataFrame:
    """企業・カテゴリ・キーワード・重要度の条件をすべて満たすニュースを返す。"""
    results = news

    if company is not None:
        results = results[results["企業"] == company]
    if category is not None:
        results = results[results["カテゴリ"] == category]
    if importance is not None:
        results = results[results[IMPORTANCE_COLUMN] == importance]

    # 空白区切りの単語を1つずつ検索する。大小文字を区別せず、記号もそのまま検索する。
    for word in keyword[:MAX_KEYWORD_LENGTH].split():
        matches = pd.Series(False, index=results.index, dtype=bool)
        for column in SEARCH_COLUMNS:
            matches |= results[column].str.contains(word, case=False, regex=False, na=False)
        results = results[matches]

    return results


def sort_news(news: pd.DataFrame, by_importance: bool = False) -> pd.DataFrame:
    """新しい順、または重要度が高い順にニュースを並べ替える。"""
    if by_importance:
        # 重要度は検証済みの1〜5の文字列。未設定の空文字列は末尾に並ぶ。
        return news.sort_values([IMPORTANCE_COLUMN, "発表日"], ascending=False)
    return news.sort_values("発表日", ascending=False, kind="stable")
