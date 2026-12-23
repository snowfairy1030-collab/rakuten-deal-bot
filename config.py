"""
設定ファイル
検索対象カテゴリ（PC周辺機器・ガジェット特化）や
フィルタリング条件、サイトの基本情報を管理します。
"""

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

# プロジェクトのルートディレクトリ
BASE_DIR = Path(__file__).resolve().parent
DOCS_DIR = BASE_DIR / "docs"
DATA_DIR = BASE_DIR / "data"
JST = timezone(timedelta(hours=9))


def get_rakuten_event_info(now_jst: datetime | None = None) -> dict[str, object]:
    """
    楽天市場の主要ポイントアップ日（5と0のつく日・ワンダフルデー・いちばの日）を自動判定します。
    """
    now = now_jst or datetime.now(JST)
    day = now.day

    if day in (5, 10, 15, 20, 25, 30):
        return {
            "is_event_day": True,
            "event_name": "5と0のつく日",
            "x_prefix": "🔥今日は楽天「5と0のつく日」ポイント4倍！",
            "site_banner": "🔥 本日は楽天「5と0のつく日」（エントリー＆楽天カード利用でポイント4倍）！まとめ買いのチャンスです",
        }
    if day == 1:
        return {
            "is_event_day": True,
            "event_name": "ワンダフルデー",
            "x_prefix": "✨今日は毎月1日「ワンダフルデー」ポイント3倍！",
            "site_banner": "✨ 本日は毎月1日「楽天ワンダフルデー」（エントリーで全ショップポイント3倍）！",
        }
    if day == 18:
        return {
            "is_event_day": True,
            "event_name": "ご愛顧感謝デー（いちばの日）",
            "x_prefix": "✨今日は18日「楽天いちばの日」最大ポイント4倍！",
            "site_banner": "✨ 本日は毎月18日「ご愛顧感謝デー（いちばの日）」（会員ランクに応じて最大ポイント4倍）！",
        }
    return {
        "is_event_day": False,
        "event_name": "",
        "x_prefix": "",
        "site_banner": "",
    }


def load_dotenv(env_path: Path | None = None) -> None:
    """外部ライブラリ不要のシンプルな .env 読み込み関数"""
    path = env_path or (BASE_DIR / ".env")
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


# サイトの基本設定
SITE_CONFIG = {
    "title": "PC＆ガジェットお得速報｜高還元・セール厳選まとめ",
    "short_title": "PC＆ガジェットお得速報",
    "description": "充電器・SSD・キーボード・イヤホン・モニターなど、レビュー高評価かつポイント高還元のPC周辺機器＆ガジェットだけをAIが毎日厳選してご紹介します。",
    "pr_notice": "※当サイトは楽天アフィリエイト等のプログラムに参加しており、適格販売により収入を得ています（PR）。価格やポイント還元率は取得時点の情報のため、最新情報はリンク先でご確認ください。",
}

# 検索対象カテゴリ定義（PC＆ガジェット特化）
# ※高ポイント還元・スーパーDEAL対象の売れ筋ガジェットを狙います
CATEGORIES = [
    {
        "id": "charging",
        "name": "充電・バッテリー",
        "icon": "🔋",
        "keyword": "Anker CIO 充電器 モバイルバッテリー",
        "queries": [
            "Anker モバイルバッテリー 充電器",
            "スーパーDEAL モバイルバッテリー 急速充電器",
            "CIO 充電器 ケーブル",
        ],
    },
    {
        "id": "desk",
        "name": "キーボード・マウス・デスク",
        "icon": "⌨️",
        "keyword": "ロジクール キーボード マウス デスク",
        "queries": [
            "ロジクール ワイヤレスマウス キーボード",
            "スーパーDEAL ワイヤレスマウス キーボード",
            "USB-C ハブ ドッキングステーション モニターアーム",
        ],
    },
    {
        "id": "storage",
        "name": "SSD・ストレージ・通信",
        "icon": "💾",
        "keyword": "外付けSSD microSD Wi-Fiルーター",
        "queries": [
            "スーパーDEAL 外付けSSD 1TB",
            "バッファロー 外付けSSD Wi-Fiルーター",
            "サンディスク SSD microSD",
        ],
    },
    {
        "id": "audio_display",
        "name": "イヤホン・モニター・周辺機器",
        "icon": "🎧",
        "keyword": "ワイヤレスイヤホン モバイルモニター",
        "queries": [
            "スーパーDEAL ワイヤレスイヤホン ノイズキャンセリング",
            "Anker Soundcore イヤホン スピーカー",
            "モバイルモニター 15.6インチ USB-C",
        ],
    },
]

# フィルタリング条件（質の高いガジェットだけを残す基準）
FILTER_RULES = {
    "min_price": 1500,           # 1,500円未満の小物ノイズ（保護フィルムや安価ケーブル等）を除外
    "min_review_average": 4.2,   # レビュー平均 4.2以上（地雷ガジェットを除外）
    "min_review_count": 15,      # レビュー件数 15件以上
    "min_point_rate": 10,        # ポイント倍率 10倍（10%）以上を優先
    "max_items_per_category": 6, # 各カテゴリでサイトに掲載する最大件数
    "hits_per_query": 15,        # 1クエリあたりの取得件数
}

# X（Twitter）投稿設定
X_CONFIG = {
    "max_posts_per_run": 1,          # 通常日の1回あたりの投稿件数（1日2回実行で計2件）
    "max_posts_on_event_day": 2,     # 5と0のつく日などイベント日の1回あたりの投稿件数
    "reply_link_mode": True,         # True: 本ポストはリンクなし、リプ欄にアフィリエイトリンクを貼る（シャドウバン対策）
    "hashtags": ["#PR", "#ガジェット", "#PC周辺機器"],
}
