"""KijiOru の画面を表示するStreamlitアプリ。"""

from pathlib import Path
from string import punctuation

import streamlit as st

from news_data import IMPORTANCE_COLUMN, MAX_KEYWORD_LENGTH, filter_news, load_news, sort_news


# app.pyのあるディレクトリを基準にすると、起動場所が変わってもCSVを読める。
DATA_PATH = Path(__file__).resolve().parent / "data" / "news.csv"
APP_NAME = "KijiOru"
CONTACT_URL = "https://github.com/naimarketradar-gif/ai-company-dashboard/issues"
COMPANY_COLORS = {"OpenAI": "blue", "Anthropic": "orange", "NVIDIA": "green", "Google DeepMind": "violet"}
# CSVの文字列をMarkdownの命令として解釈させないための変換表。
MARKDOWN_ESCAPES = str.maketrans({char: "\\" + char for char in punctuation})


def escape_markdown(value: str) -> str:
    """CSV由来の記号を、見たままの文字として表示する。"""
    return value.translate(MARKDOWN_ESCAPES)


def show_news_card(row) -> None:
    """1件のニュースをカードとして表示する。"""
    company = row["企業"]
    with st.container(border=True):
        st.badge(company, color=COMPANY_COLORS.get(company, "gray"))
        st.caption(f"{row['発表日']:%Y/%m/%d}　｜　{escape_markdown(row['カテゴリ'])}")
        importance = row[IMPORTANCE_COLUMN]
        if importance:
            st.caption(f"重要度（編集上の目安） {importance}/5")
        st.subheader(escape_markdown(row["日本語タイトル"]), anchor=False)
        st.markdown(escape_markdown(row["日本語要約"]), unsafe_allow_html=False)
        st.link_button("公式発表を読む ↗", row["公式URL"])


def show_site_information() -> None:
    """利用目的、注意事項、連絡窓口を掲載する。"""
    with st.expander("利用上の注意・プライバシー・お問い合わせ"):
        st.markdown(
            "**掲載情報について**\n\n"
            "本サイトは個人の学習・情報提供を目的とした非公式サイトです。"
            "掲載企業による運営・承認・協賛・提携はありません。"
            "各社の公式発表をもとに、生成AIの支援を受けて日本語の見出しと要約を作成しています。"
            "掲載情報は発表時点の内容であり、最新情報・正確な条件はリンク先でご確認ください。"
            "企業名・製品名に関する権利は各権利者に帰属します。"
            "重要度は学習・情報収集の優先度を示す編集上の目安です。"
            "掲載内容は投資助言や売買の推奨を目的とするものではありません。"
        )
        st.markdown(
            "**プライバシーについて**\n\n"
            "本アプリは会員登録、検索語や個人情報をデータとして保存する機能、"
            "独自のアクセス解析機能を設けていません。"
            "検索欄には個人情報や秘密情報を入力しないでください。"
            "Streamlit Community Cloudで公開する場合は、同サービスが閲覧状況を集計します。"
            "詳しくは[Streamlitのプライバシーポリシー](https://streamlit.io/privacy-policy)をご確認ください。"
            "外部サイトでは、それぞれのサイトの利用条件とプライバシーポリシーをご確認ください。"
        )
        st.markdown(
            f"**お問い合わせ**\n\n掲載内容の誤りや権利に関するご連絡は"
            f"[GitHub Issues]({CONTACT_URL})へお願いします。"
            "公開の投稿欄なので、個人情報や脆弱性の詳細は記載しないでください。"
        )


def main() -> None:
    st.set_page_config(page_title=APP_NAME, page_icon="📡", layout="centered")

    st.title(APP_NAME)
    st.caption("海外AI企業の公式発表を、日本語でチェック。")
    st.caption("個人開発の非公式サイト ｜ 生成AIの支援による日本語要約")
    show_site_information()

    news, messages = load_news(DATA_PATH)

    # 指標は絞り込み前の、有効な登録ニュース全体を集計する。
    news_metric, company_metric = st.columns(2)
    news_metric.metric("登録ニュース数", f"{len(news)} 件", border=True)
    company_metric.metric("登録企業数", f"{news['企業'].nunique()} 社", border=True)

    for message in messages:
        st.warning(message)

    if news.empty:
        st.info("表示できるニュースがありません。data/news.csv に公式発表を追加してください。")
        return

    st.subheader("ニュースを探す", anchor=False)

    company_column, category_column = st.columns(2)
    companies = sorted(news["企業"].unique())
    categories = sorted(news["カテゴリ"].unique())

    company = company_column.selectbox(
        "企業名", [None, *companies], format_func=lambda value: "すべて" if value is None else value
    )
    category = category_column.selectbox(
        "カテゴリ", [None, *categories], format_func=lambda value: "すべて" if value is None else value
    )
    importance_column, sort_column = st.columns(2)
    importance_labels = {
        None: "すべて", "5": "5/5", "4": "4/5", "3": "3/5", "2": "2/5", "1": "1/5", "": "未設定",
    }
    importance = importance_column.selectbox(
        "重要度", list(importance_labels), format_func=importance_labels.__getitem__
    )
    sort_order = sort_column.selectbox("並び替え", ["発表日の新しい順", "重要度の高い順"])
    keyword = st.text_input(
        "キーワード検索", placeholder="例：GPT、推論、コーディング", max_chars=MAX_KEYWORD_LENGTH
    )

    results = filter_news(news, company, category, keyword, importance)
    results = sort_news(results, by_importance=sort_order == "重要度の高い順")

    st.divider()
    st.caption(f"{len(results)}件を表示　｜　{sort_order}")

    if results.empty:
        st.info("条件に一致するニュースがありません。絞り込みやキーワードを変更してください。")
        return

    for _, row in results.iterrows():
        show_news_card(row)


if __name__ == "__main__":
    main()
