# 毎日のお得速報（楽天スーパーDEAL・高還元 自動更新ボット）

楽天市場の公式APIから**「日用品・食品・美容コスメ・生活家電」の高ポイント還元＆高レビュー商品**を自動抽出し、AIでわかりやすく要約して**静的Webサイトの自動更新**と**X（Twitter）への自動投稿**を行う仕組みです。

- **外部ライブラリ不要**（Python標準ライブラリのみで動作）
- **サーバー代0円**（GitHub Pages + GitHub Actions の無料枠で毎日自動稼働）
- **ステマ規制対応**（PR表記・楽天クレジット表記を自動出力）

---

## 1. まずはローカルで動作確認（APIキー不要）

```powershell
python main.py --demo
```

実行すると `docs/index.html` が生成されます。ブラウザで開くと実際のサイト画面を確認できます。

---

## 2. 本番稼働に必要なAPIキー（すべて無料で取得可能）

### ① 楽天ウェブサービス & 楽天アフィリエイト（必須）
1. [楽天ウェブサービス](https://webservice.rakuten.co.jp/) に楽天IDでログインし、「アプリID発行」から新規アプリを登録（アプリ名やURLは仮でも可）→ **`アプリID (applicationId)`** をコピー
2. 同じ画面に表示される **`アフィリエイトID`** をコピー（未登録の場合は [楽天アフィリエイト](https://affiliate.rakuten.co.jp/) を開いて同意するだけ・審査なし）

### ② Gemini API（おすすめ：AIによる3行要約・自然なX投稿文）
1. [Google AI Studio](https://aistudio.google.com/apikey) にGoogleアカウントでログイン
2. 「APIキーを作成」をクリックして **`GEMINI_API_KEY`** をコピー（無料枠あり／有料でも月数十円〜）

### ③ X (Twitter) API（X自動投稿を使う場合）
1. [X Developer Portal](https://developer.x.com/) で無料（Free）プランに登録し、アプリを作成
2. アプリの「User authentication settings」で **Read and write** 権限を有効化
3. 「Keys and tokens」から以下の4つを取得
   - `X_API_KEY`（API Key）
   - `X_API_SECRET`（API Key Secret）
   - `X_ACCESS_TOKEN`（Access Token）
   - `X_ACCESS_TOKEN_SECRET`（Access Token Secret）

---

## 3. ローカルで本番データをテストする

1. `.env.example` をコピーして `.env` にリネーム
2. 取得したキーを `.env` に記入
3. 実行して確認（まずはXに投稿せずプレビューのみ）

```powershell
python main.py
```

問題なければ、Xへのテスト投稿も試せます：

```powershell
python main.py --post-x
```

---

## 4. 完全自動運用（GitHub Pages + GitHub Actions・無料）

1. GitHubで新しいリポジトリを作成し、このフォルダの中身をアップロード（`.env` は `.gitignore` で除外されるため安全です）
2. リポジトリの **Settings → Pages** を開き、Source を **Deploy from a branch**、Branch を `main` / `/docs` に設定して保存
   - 数分で `https://<あなたのID>.github.io/<リポジトリ名>/` でサイトが公開されます
3. リポジトリの **Settings → Secrets and variables → Actions** を開く
   - **Secrets** に以下を登録：
     - `RAKUTEN_APP_ID`
     - `RAKUTEN_AFFILIATE_ID`
     - `GEMINI_API_KEY`
     - （X投稿を使う場合）`X_API_KEY`, `X_API_SECRET`, `X_ACCESS_TOKEN`, `X_ACCESS_TOKEN_SECRET`
   - **Variables** に以下を登録：
     - `SITE_URL`（上で公開されたサイトのURL）
4. **Actions** タブから「Daily Rakuten Deal Update」を手動実行（Run workflow）して成功すれば完了！以降は毎日 8:00 と 20:00 に自動でサイト更新＆X投稿が行われます。

---

## カスタマイズ方法 & 収益強化機能（v2）

- **シャドウバン対策（リプ欄リンク方式）**：デフォルトで本ポストにURLを入れず、直後のリプライにアフィリエイトリンクを自動投稿します（`config.py` の `reply_link_mode` で切替可）。
- **楽天イベント日ブースト**：毎月「5と0のつく日」「1日（ワンダフルデー）」「18日（いちばの日）」を自動判定し、Webサイトにイベントバナーを表示＆Xの投稿枠を自動で1件→2件に増やします。
- **1日30分の手動ブースト用下書き**：実行のたびに上位5件のコピペ用下書きを `data/daily_drafts.txt` に出力します。セール日に一言足して固定ポストにすると効果的です。
- **投稿実績ログ**：実投稿した商品の履歴が `data/post_log.csv` に自動蓄積されるため、どのジャンルが反応が良いかの振り返りに使えます。
- 検索キーワードやカテゴリ、最低レビュー評価・還元率の条件は `config.py` を編集するだけで変更できます。
