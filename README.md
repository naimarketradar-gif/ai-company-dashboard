# KijiOru（キジオル）

海外AI企業の公式発表を日本語で閲覧できる、個人開発の非公式Webアプリです。新モデルや製品・APIの更新などの動向を一覧表示し、各社の一次情報へのリンクから詳細を確認できます。Python、Streamlit、pandasを使い、CSVで管理しているニュースを表示します。アプリの利用に有料APIやAPIキーは不要です。

KijiOruは「記事を織る」という意味を込めた名称です。2026年12月19日にWeb検索と[J-PlatPat](https://www.j-platpat.inpit.go.jp/t0100)（出願・登録情報）で英字・カタカナ・ひらがなの同名を調査し、同一商標は検索結果0件でした。カタカナの称呼類似検索も行い、ソフトウェア・情報提供に関連する区分の結果を確認しました。検索結果は商標登録や将来の権利侵害がないことを保証するものではありません。

## できること

- 発表日の新しい順、重要度の高い順でニュースを読む
- 企業名、カテゴリ、キーワード、重要度で絞り込む
- 公式発表をもとに作成した日本語タイトルと要約を確認する
- 学習・情報収集の優先度の目安（重要度1〜5）を確認する
- 公式発表へのリンクを開く
- 有効な登録ニュース数と企業数を確認する

## macOSでの起動方法

ターミナルで、このREADMEがある `ai-company-dashboard` フォルダに移動してください。GitHubから取得した場合は、クローン先のフォルダを使用します。

初回だけ、仮想環境を作成してライブラリをインストールします（動作確認に使用したPythonは3.13です）。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

2回目以降は仮想環境を有効にするところから始められます。

```bash
source .venv/bin/activate
python -m streamlit run app.py
```

ブラウザで `http://localhost:8501` を開いてください。終了するときはターミナルで `Control + C` を押します。

## ニュースの追加方法

`data/news.csv` に、公式サイトで確認した発表を1行ずつ追記します。UTF-8で保存してください。現在はOpenAI、Anthropic、NVIDIA、Google DeepMindの公式発表を掲載しています。日本語タイトルと要約は、発表時点の事実をもとに生成AIの支援を受けて独自の文章で整理しています。

| 列名 | 入力方法 |
| --- | --- |
| 企業 | 発表元の企業名 |
| 発表日 | `YYYY-MM-DD` の形式 |
| カテゴリ | AIモデル、AIインフラ、ローカルAIなど |
| 日本語タイトル | 発表内容を日本語で簡潔に表した見出し |
| 日本語要約 | 公式発表の内容を日本語で要約 |
| 公式URL | 企業に対応する公式発表ページの正規HTTPS URL |
| 重要度（任意） | 1〜5の整数。情報収集の優先度として編集時に設定する |

最初の6列は必須です。重要度は空欄でも構いません。目安は5が主要モデル・基盤・安全方針、4が重要な製品・研究発表、3が活用事例、2が限定的な更新、1が参考情報です。本文中に半角カンマや改行があるときは、その項目全体を二重引用符で囲みます。必須項目の空欄・不正な日付・許可されていないURL・不正な重要度がある行は警告とともに除外します。CSVの形式が壊れている場合やデータがない場合は案内メッセージを表示します。

偽の公式サイトへの誘導を防ぐため、各社の公式記事の掲載先を限定しています。許可範囲は `openai.com/index/`、`www.anthropic.com/news/`、`nvidianews.nvidia.com/news/`、`blogs.nvidia.com/blog/`、`deepmind.google/blog/`、`blog.google/innovation-and-ai/models-and-research/gemini-models/` の記事URLと、Anthropicの公式記事 `https://www.anthropic.com/conjectures` です。HTTPSのみ、英数字・ハイフン・アンダースコアの記事名のみを受け付け、クエリやフラグメントを外した正規URLを登録してください。新しい企業や公式サイトを追加するときは、確認したドメインと掲載先を `news_data.py` に追加します。URLの形式・掲載先を自動検査し、内容やリンクの有効性は登録時に公式サイトで確認します。

絞り込みは複数の条件を組み合わせられます。重要度は1〜5の各段階と未設定から選べます。キーワードは企業、カテゴリ、日本語タイトル、日本語要約から検索します。英文字の大小を区別せず、空白で複数の単語を入力した場合はすべての単語を含むニュースを表示します。検索語は120文字までで、登録数は絞り込み前の件数です。

最初は発表日の新しい順で、最新ニュースが先頭に表示されます。「並び替え」で重要度の高い順に切り替えられます。同じ重要度の記事は新しい順になり、重要度が未設定の記事は最後に表示されます。

### 公式ニュース候補を手動で登録する

[OpenAIの利用規約](https://openai.com/ja-JP/policies/terms-of-use/)にはサービスのデータの自動抽出に関する制限があります。公式RSSへの適用範囲と許可を確認できるまで、`collect_news.py` のOpenAI向けRSS自動取得設定を停止しています。収集済みの `data/rss_candidates.csv` はローカルの参照資料です。

代替の方法として、次の公式ニュースページをブラウザで閲覧し、記事を自分で確認します。

- [OpenAI](https://openai.com/news/)
- [Anthropic](https://www.anthropic.com/news)
- [NVIDIA](https://nvidianews.nvidia.com/)
- [Google DeepMind](https://deepmind.google/blog/)

Macのターミナルでアプリのフォルダに移動し、次のコマンドを実行します。アプリの基本ライブラリ（requirements.txt）がインストールされていれば使えます。

```bash
source .venv/bin/activate
python manual_news.py
```

確認した企業名、記事の発表日、自分の言葉で作った日本語タイトル、公式URLを順に入力します。

- 入力した情報を `data/manual_candidates.csv` に保存します。日付・公式URL・数式として扱われる記号・URLの重複を確認します。
- 公開済みの `data/news.csv` と手動候補を照合します。以前のRSS候補も、公式ページを自分で確認した後に手動候補へ登録できます。
- 手動候補CSVもGitHubの公開対象から除外しています。公開前にカテゴリ・日本語要約・重要度を確認して `data/news.csv` に登録します。
- 手動登録スクリプトはローカルCSVを処理するだけなので、APIキーや追加の有料サービスは必要ありません。

RSSは、サイトが記事情報をXMLで配信する仕組みです。`python collect_news.py` を実行すると、OpenAI向けの取得停止メッセージを表示して終了します。公式な許可を確認できた場合にのみ再開を検討します。

### NVIDIAの公式RSS（取得停止中）

[NVIDIAの公式RSS利用条件](https://www.nvidia.com/en-us/about-nvidia/rss/)では、個人の情報収集・非商用目的に無料で提供されています。公開アプリ向けの記事選定での利用許可を明確に確認できなかったため、2026年12月22日にNVIDIA向けの取得も停止しました。次のコマンドは停止メッセージを表示します。

```bash
source .venv/bin/activate
python -m pip install -r requirements-collector.txt
python collect_news.py --company NVIDIA
```

- 以前の候補収集で保存した公開日時、原文タイトル、URLは `data/nvidia_rss_candidates.csv` に保持しています。候補ファイルは個人の確認用でGitHubの管理対象外です。
- 自動テストでは、架空のXMLを使用して公開済み・保存済みURLの照合、日付のUTCへの統一、CSVの保存、HTTP制限・時間切れ・不正な応答の中断を検証します。
- 公開アプリからRSSへの接続は行われません。自動定期実行や有料APIも使用していません。

### 追加のRSS候補

[Google DeepMindのGoogle公式ニュースページ](https://blog.google/innovation-and-ai/models-and-research/google-deepmind/)に [RSS feed](https://blog.google/rss/) の案内があります。Google全体の配信先なので、導入時はDeepMindの記事に限定し、日付と公式記事URLを検査する必要があります。[Googleの利用規約](https://policies.google.com/terms?hl=ja)と機械可読のアクセス指示を確認し、公開用の記事選定への利用条件が明確になるまで追加・取得は行いません。

### 確認済みニュースをダッシュボードに反映する

公式原文を確認して自分の言葉で日本語タイトルと要約を作成し、上の表と同じ順序の7列で `data/reviewed_news.csv` を作ります。必要なら `data/news.csv` の見出し行をコピーして使用してください。原文タイトルや個人的な考察は確認用の別資料に記録します。

```bash
python publish_news.py data/reviewed_news.csv
```

全件の入力と公式URLを検査してから新しい記事を `data/news.csv` に追加します。不正な行が1つでもあれば中断し、同じURLは繰り返し実行しても追加されません。確認済みCSVはGitHubの管理対象外です。公開用CSVの更新をGitHubに反映すると、Streamlitで最新の記事を閲覧できます。

### 日本語要約の下書きをローカルLLMで作る

1. 公式記事をブラウザで確認し、発表主体、モデル名、日付、数値や比較条件を自分の言葉で英文の事実メモ `data/summary_input.txt` に整理します。
2. [LM Studio](https://lmstudio.ai/download) のローカル推論機能を使う場合は、ダウンロード済みのQwen3 8B（[モデルライセンス](https://huggingface.co/Qwen/Qwen3-8B) はApache 2.0）を読み込み、識別名を `qwen3-8b-local` にします。既にあるGGUFもインポートできます。[LM Studioの利用条件](https://lmstudio.ai/app-terms)に沿って個人のMac内で利用します。クラウドモデルや検索機能は利用せず、ローカルモデルのみ使用してください。
3. [サーバー設定](https://lmstudio.ai/docs/developer/core/server/settings)で認証を有効にし、Serve on Local Network、CORS、MCPの利用を無効にします。ローカル専用の認証トークンを作成し、GitHubから除外された `data/.summary_token` に保存します。ファイルの読み取り権限は自分だけに設定します。トークンはMac内の接続保護に使う無料の認証情報です。サーバーの待ち受け先は `127.0.0.1:1234` に設定してください。
4. 次のコマンドをMac上で実行します。`summary_prompt.txt` の指示を使い、要約結果、重要ポイント3つ、数値・条件、処理時間を `data/summary_draft.json` に未確認の下書きとして保存します。

```bash
source .venv/bin/activate
python -m pip install -r requirements-collector.txt
python summarize_news.py data/summary_input.txt
```

5. 出力を公式原文と照合し、誤りや不自然な日本語を修正します。公開する場合は編集者が確認済みのCSVを作成して `publish_news.py` を実行します。ローカルサーバーは終了します。

公開アプリはローカル要約を実行せず、下書きや認証情報はGit管理対象外です。[LM Studioのオフライン機能](https://lmstudio.ai/docs/app/offline)や[ローカルAPI](https://lmstudio.ai/docs/developer/openai-compat)を利用できる設計です。2026年12月22日の検証は、既にMacにあったモデルを[llama.cpp](https://github.com/ggml-org/llama.cpp)で起動して行いました。LM Studio自体のインストール・実機動作は未検証です。

検証では[Gemini Decision 2の公式記事](https://blog.google/innovation-and-ai/models-and-research/gemini-models/gemini-decision-2/)から独自に作成した英文メモを、Qwen3 8BとChatGPTの無料Web画面で比較しました。ローカルは約7.58秒、ChatGPTは約20秒以内に要約の完了を観測しました。原文との6項目の照合では、それぞれ5件・6件が完全一致しました。指定した要約の長さの目安は両者とも超えたため、公開時に編集します。サンプル1件の結果であり、測定方法が異なるため厳密な速度比較はできません。

### 利用条件を確認した公式記事の本文取得と自動要約

検証対象は、CC BY-SA 3.0以降を明示した [Mozilla Hacks](https://hacks.mozilla.org/) の3記事と、CC BY 4.0を明示した [Chrome for Developers](https://developer.chrome.com/blog) の2記事です。記事ごとの著者・発表日・URL・ライセンスは `fetch_article.py` の許可リストで管理します。OpenAIとNVIDIAのRSS停止設定を継続しています。[Mozillaの利用条件](https://www.mozilla.org/en-US/about/legal/terms/mozilla/)・[Mozillaのrobots.txt](https://hacks.mozilla.org/robots.txt)・[Chrome公式記事での再テスト](docs/chrome-summary-retest.md)

| ライブラリ | 役割 |
| --- | --- |
| [requests](https://requests.readthedocs.io/) | HTTPSでHTMLを取得。通信・サイズ・時間上限とリダイレクト制限を設定する |
| [BeautifulSoup](https://beautiful-soup-4.readthedocs.io/en/latest/) | HTMLから指定した本文要素を抽出し、メニュー・広告・著者紹介などを除去する（採用） |
| [Trafilatura](https://trafilatura.readthedocs.io/en/latest/) | 一般的なHTMLから主要本文を自動推定する。比較検証に使用する |

#### RSSに含まれる情報

[RSSの仕様](https://www.rssboard.org/rss-specification)では記事概要に `description` が用いられ、`content:encoded` を使う配信先もあります。Mozillaの公式RSSを1回確認した結果、20件すべてに概要と本文用フィールドがありました。本文の完全性は配信先によって異なります。次のコマンドは概要と本文用フィールドの件数だけを表示します。

```bash
python fetch_article.py --rss-info
```

#### ローカルで公式記事を要約する

LM Studioの無料ローカル機能でQwen3 8Bを読み込んでください。Macに既にあるGGUFモデルを公式CLIでインポートし、次のように読み込めます。

```bash
~/.lmstudio/bin/lms load qwen3-8b --context-length 8192 --identifier qwen3-8b-local
python -m pip install -r requirements-collector.txt
python summarize_news.py --local-cli --output-dir data/.article-chrome-retest \
  --article https://developer.chrome.com/blog/gemini-nano-cpu-support \
  --article https://developer.chrome.com/blog/chrome-at-io26
```

`--local-cli` は許可確認済みの公開記事専用で、Mac内のLM Studio CLIを利用します。モデル検索は行わず、認証トークンをコマンドに渡す必要はありません。HTTP経由の要約を使う場合は、上のサーバー認証設定を行い、`--local-cli` を省略してください。

- 取得のたびにrobots.txtを確認し、HTTPSの固定URL・10秒以上の間隔・応答規模制限を適用します。制限やエラーがあれば自動再試行せず中断します。
- `--article` は1件ずつ指定し、`--all-approved` で許可リストの全件を要約できます。生成結果は `article_summaries.csv`、照合用の本文は `article_sources.json` です。`--output-dir` に新しいフォルダを指定すると、前回のファイルを保持したまま別の場所に保存できます。省略時は `data/` に保存します。GitHubの公開対象から外すには、例のように `data/.article-名前/` を指定します。
- 下書きには重要ポイント3つ、数値・単位と条件、原文著者、ライセンス、経過時間を記録します。数値の文字照合は自動、数値の意味・比較条件・事実関係は人が確認します。公開する場合は著作者・出典・ライセンス・変更を明示し、Mozillaの記事を翻訳するなど派生物を共有する場合は[CC BY-SA 3.0の条件](https://creativecommons.org/licenses/by-sa/3.0/)に沿って公開します。

2026年12月23日の実測では、3記事の要約処理は約24.34秒、34.54秒、21.55秒でした。重要な数値10件のうち9件は文字表記が一致し、原文の意味・条件を含む照合では8件がそのまま使用可能、2件は修正が必要でした。確認用の3記事はStreamlitの一時プレビューで検索・公式リンクの表示を確認しました。

### 掲載内容の管理方針

- 公式発表の事実を確認し、自分の言葉で短くまとめます。記事全文、原文タイトル、企業ロゴ、記事の写真や図表は公開データに含めません。
- 発表日と公式URLを必ず記録します。企業が公表する将来予測や性能値を、実現済みの事実として扱わないようにします。
- 利用条件は[OpenAI](https://openai.com/policies/terms-of-use/)、[Anthropic](https://www.anthropic.com/legal)、[NVIDIA](https://www.nvidia.com/en-us/about-nvidia/terms-of-service/)、[Google](https://policies.google.com/terms)の公式サイトで確認します。外部資料の転載や自動取得を導入する場合は、事前に許諾・利用規約を確認します。
- 著作権の基本的な考え方は[文化庁の解説](https://www.bunka.go.jp/seisaku/chosakuken/seidokaisetsu/chosakukensha_fumei/)を参照してください。

## 利用上の注意・プライバシー・お問い合わせ

本サイトは学習・情報提供を目的とした独立した非公式サイトです。掲載企業による運営・承認・協賛・提携はありません。企業名・製品名の権利は各権利者に帰属します。最新情報や正確な条件は各公式発表を参照してください。掲載内容は投資助言や売買の推奨を目的とするものではありません。

会員登録、アプリによる検索語・個人情報の保存、独自のアクセス解析は実装していません。Streamlit Community Cloudで公開する場合は、同サービスが[閲覧状況の集計](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app/app-analytics)を行います。[Streamlitのプライバシーポリシー](https://streamlit.io/privacy-policy)もご確認ください。検索欄や公開の問い合わせ欄に秘密情報・個人情報を書き込まないでください。

掲載情報の誤りや権利に関する連絡は[GitHub Issues](https://github.com/naimarketradar-gif/ai-company-dashboard/issues)で受け付ける方針です。脆弱性の詳細は [SECURITY.md](SECURITY.md) に従い、公開のIssueに投稿しないでください。

## ファイル構成

| ファイル | 役割 |
| --- | --- |
| `app.py` | Streamlitの画面、入力、ニュースカード、集計表示 |
| `news_data.py` | CSVの読み込み、入力チェック、並べ替え、検索 |
| `collect_news.py` | RSS候補収集・重複確認（OpenAI・NVIDIAの自動取得は停止中） |
| `fetch_article.py` | 許可確認済みの公式記事の本文取得・抽出、RSS項目の確認 |
| `summarize_news.py` | ローカルモデルによる日本語要約・重要ポイント・数値の下書き作成と処理時間の計測 |
| `summary_prompt.txt` | 固有名詞・数値を保持する日本語要約の指示文 |
| `publish_news.py` | 確認済みの日本語ニュースを公開用CSVに追加する |
| `manual_news.py` | 手動で確認したニュース情報をローカルの候補CSVに登録する |
| `data/news.csv` | 公式発表のデータ |
| `requirements.txt` | 必要なPythonライブラリと動作確認済みのバージョン |
| `requirements-collector.txt` | ローカルのニュース収集・収集テストに必要なライブラリ |
| `.streamlit/config.toml` | 画面の配色などの設定 |
| `.gitignore` | 仮想環境、秘密情報、キャッシュなどをGitの管理対象から外す設定 |
| `tests/` | データ処理と画面の動作を自動確認するテスト |
| `SECURITY.md` | セキュリティに関する連絡方法と公開前の確認方法 |

## テスト

仮想環境を有効にした状態で実行します。

```bash
python -m pip install -r requirements-collector.txt
python -m unittest discover -s tests -v
```

CSVの読み込み、日付の並べ替え、検索、入力不備、ニュースが空の場合、画面での絞り込み、偽装URLやマークアップの無効化、RSSの停止・解析、候補CSV保存、手動登録、確認済み記事の反映、重複の防止、通信エラー時の中断、ローカル要約の接続条件と保存などを確認します。自動テストは架空のRSSと一時ファイルを使用します。

## GitHubで管理するとき

`.venv` や `.env`、`.streamlit/secrets.toml` などの秘密情報は `.gitignore` で除外しています。公開前に `git status --short` で対象ファイルを確認してください。アプリの起動にAPIキーや秘密情報は必要ありません。

## Streamlit Community Cloudで公開する場合

[Community Cloud](https://docs.streamlit.io/deploy/streamlit-community-cloud)では無料で公開できます。公開前に以下を確認します。

- 公開予定のGitHubブランチに秘密情報や私的なファイルが含まれていないことを確認します。GitHub上の最新変更と手元の変更を同期してから公開します。
- デプロイ設定でPython 3.13（ローカルの動作確認に使用したバージョン）を選択し、クラウド上でも起動確認を行います。[設定方法](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy)
- 公開アプリはリンクを知った人以外にも、検索エンジンから見つかる場合があります。GitHub Issuesが有効でログアウト時にも表示できること、非公開の脆弱性報告窓口が利用できることを確認してから共有設定を公開にします。[共有設定](https://docs.streamlit.io/deploy/streamlit-community-cloud/share-your-app)・[検索エンジンへの掲載](https://docs.streamlit.io/deploy/streamlit-community-cloud/share-your-app/indexability)
- Streamlitの閲覧状況の集計やログはホスティングサービスの機能です。特にワークスペースの参加者間ではアカウント情報を見られる場合があるため、公開目的に不要な権限を付与しないようにします。[閲覧状況の集計](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app/app-analytics)
- 無料枠には資源の制限があり、混雑で利用できなくなる場合があります。一定時間アクセスがないと休止する可能性もあります。[資源制限と休止](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app)
- GitHubアカウントを保護し、必要なリポジトリへの権限だけを許可します。CSV・ライブラリ更新後は再テストし、掲載内容と依存関係を定期的に見直します。[セキュリティの考え方](https://docs.streamlit.io/deploy/streamlit-community-cloud/get-started/trust-and-security)
