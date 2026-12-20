# セキュリティについて

## 報告方法

掲載内容の誤りや一般の不具合は [GitHub Issues](https://github.com/naimarketradar-gif/ai-company-dashboard/issues) から連絡してください。個人情報・APIキー・攻撃に使える詳しい手順は公開のIssueに記載しないでください。

Webアプリを一般公開する前に、Issuesが有効であり、ログアウトしたブラウザでも問い合わせ先にたどり着けることを確認します。

脆弱性の連絡には、リポジトリの [Security Advisories](https://github.com/naimarketradar-gif/ai-company-dashboard/security/advisories) にある非公開の報告機能を利用してください。公開前にリポジトリ管理者がPrivate vulnerability reportingを有効にし、報告できることを確認します。報告ボタンが見当たらない場合は、公開Issueで非公開の連絡方法だけを問い合わせてください。

## 安全のための実装

- 公式発表へのリンクは、企業ごとに指定したHTTPSのドメイン・記事パスだけを許可します。
- CSVのタイトル・要約・カテゴリに含まれるMarkdown記号をエスケープし、HTMLの直接描画は無効にしています。
- 検索は文字列の部分一致で行い、正規表現として評価しません。検索語は120文字までです。
- StreamlitのCORS・XSRF保護を有効にし、アプリのエラー詳細や静的ファイルの直接提供を無効にしています。
- 開発コンテナでも同じStreamlitの保護設定を使用し、requirements.txtに記載したライブラリのバージョンをインストールします。
- 会員登録、ファイルアップロード、支払い、個人情報の保存、APIキーの使用はありません。
- 仮想環境や秘密情報はGit管理から除外しています。

## 定期的な確認

無料の公開ツールで、公開前やライブラリ更新時に以下を確認します。

| 確認内容 | 方法 |
| --- | --- |
| 入力処理と画面の動作 | `python -m unittest discover -s tests -v` |
| 依存ライブラリの整合性 | `python -m pip check` |
| 既知の依存ライブラリの脆弱性 | [pip-audit](https://github.com/pypa/pip-audit) |
| Pythonコードの危険な処理 | [Bandit](https://github.com/PyCQA/bandit) |
| 秘密情報候補 | [detect-secrets](https://github.com/Yelp/detect-secrets)、`git status --short`、Git履歴の確認 |

検査ツールはアプリを動かす環境とは別の仮想環境にインストールできます。既知の脆弱性を調べるには公開情報へのネットワーク接続が必要です。これらの検査で全ての脆弱性を発見できるわけではありません。

### 2026年12月20日のローカル検査結果

| 検査 | 結果 |
| --- | --- |
| 自動機能テスト | 24件合格 |
| 実データとローカル起動 | 18件・4社、絞り込み・検索・重要度・2種類の並び替え・リンク、ヘルスチェック正常 |
| 依存関係の整合性 | エラーなし |
| pip-audit（アプリの仮想環境） | 既知の脆弱性0件 |
| Bandit（app.py、news_data.py） | 検出事項0件 |
| detect-secrets（公開候補ファイル） | 秘密情報候補0件 |

検査時点での結果です。公開先では使用するPythonのバージョン、依存ライブラリ、アプリの共有・権限設定が変わる場合があるため、実際のデプロイ時にも確認します。
