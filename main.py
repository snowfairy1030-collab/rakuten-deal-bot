"""
メイン実行スクリプト
1. 楽天APIから高還元（スーパーDEAL等）商品を取得
2. Gemini APIでおすすめポイント3行要約＆X投稿文を生成
3. 静的Webサイト（docs/index.html）を自動生成
4. （オプション）目玉商品をXに自動投稿

使い方:
  python main.py              # .env設定を使って実行（キー未設定時はデモデータ）
  python main.py --demo       # デモデータで強制実行（動作確認用）
  python main.py --post-x     # Webサイト更新に加えてXにも実投稿する
"""

from __future__ import annotations

import argparse
import os

from ai_summarizer import summarize_items
from config import load_dotenv
from rakuten_client import fetch_deals
from site_generator import generate_site
from x_poster import post_top_deals


def main() -> None:
    parser = argparse.ArgumentParser(
        description="楽天スーパーDEAL・高還元ピックアップ自動更新ツール"
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="APIキーを使わずにデモデータで動作確認を行います",
    )
    parser.add_argument(
        "--post-x",
        action="store_true",
        help="X（Twitter）への実投稿を実行します（未指定時はプレビューのみ）",
    )
    args = parser.parse_args()

    load_dotenv()
    site_url = os.environ.get("SITE_URL", "").strip()

    print("[1/4] 楽天市場から高還元商品を取得中...")
    items = fetch_deals(demo=args.demo)
    print(f"      -> {len(items)} 件の商品を取得しました。")

    print("[2/4] AI要約・X投稿文を生成中...")
    items = summarize_items(items, site_url=site_url)

    print("[3/4] 静的Webサイト（docs/index.html）を生成中...")
    index_path = generate_site(items)
    print(f"      -> 生成完了: {index_path}")

    print("[4/4] X投稿処理...")
    post_top_deals(items, dry_run=not args.post_x)

    print("\nすべての処理が完了しました！")


if __name__ == "__main__":
    main()
