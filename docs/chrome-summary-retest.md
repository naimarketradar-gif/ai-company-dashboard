# Chrome公式記事2件での要約再テスト

2026年12月24日、Mozillaで検証済みの手順をGoogleの公式ブログ2件で再テストした。Chrome for Developersの両ページにはCC BY 4.0の表示がある。利用規約とrobots.txtを確認し、対象のHTTPS URLを固定して10秒以上間隔を空けて本文を取得した。記事名・著者・発表日・公式URL・ライセンスを記録し、写真・動画・コード例・外部リンク先の資料は要約に使わなかった。[Googleの利用規約](https://policies.google.com/terms?hl=ja)・[Google Developersのサイトポリシー](https://developers.google.com/terms/site-policies)・[robots.txt](https://developer.chrome.com/robots.txt)・[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

## 原文との照合

| 記事 | 最終実測 | 取得できた数値と確認結果 | 省かれた情報・修正した箇所 |
| --- | --- | --- | --- |
| [Gemini NanoのCPU対応](https://developer.chrome.com/blog/gemini-nano-cpu-support)（2025-10-01） | 10.888秒、81文字 | Chrome 140はCPU対応の順次展開を案内したバージョン。原文と一致。 | 日本語要約にバージョン番号と順次展開であることを補った。端末ごとの動作条件や速度の実測値は記事に示されていない。 |
| [Google I/O 2026のChrome発表](https://developer.chrome.com/blog/chrome-at-io26)（2026-05-19） | 17.788秒、114文字 | Chrome 149はWebMCPの試験提供、Chrome 148はPrompt APIの安定版。Gemma 197Mは原文のモデル名として一致。 | Androidの機能は発表時点では提供予定。利用可能と断定した記述を画面プレビューから外した。WebMCPの試験提供と、下書きの数値欄から省かれたChrome 147での要素単位の画面遷移を補った。 |

最終出力の数値欄4項目はすべて原文と文字表記が一致した。初回は両方の原文タイトルにブックマークの操作文が混ざったため、著者欄・日付欄も含めて抽出対象を見直し、取得済みのHTMLから再生成した。取得した必須項目は2記事とも揃った。記事本文を使用したため、RSSの概要は今回の対象外。

## 保存と表示

- PythonからLM Studioの公式CLIで、Mac内の既存Qwen3 8Bを使用した。ローカル推論の平均は約14.34秒。記事取得やモデル読み込みの時間は含まない。トークンや有料サービスは使わず、検証後にモデルを解放した。
- 未確認の要約CSVと照合用の本文は、Gitから除外される `data/.article-chrome-retest/` に保存した。前回の要約CSV・本文・プレビューと `data/news.csv` は作業前後で同じ内容だった。
- 原文を確認したプレビュー2件を公開用CSVのコピーに追加し、既存のローカルデータ31件の保持と、再実行時に追加が0件になることを確認した。StreamlitのローカルテストでGoogleの絞り込み、日本語要約、原文リンク、数値での検索を確認した。テスト中だけ2記事のURLを画面表示用の許可リストに加えた。
- 自動テスト55件が合格した。本文と要約の下書きは公開リポジトリへの追加対象から外し、公開用CSVの内容は維持した。
