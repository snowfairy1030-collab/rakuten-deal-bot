"""
楽天市場API（Ichiba Item Search API）クライアント
高ポイント還元（スーパーDEAL等）かつ高レビューの商品を取得し、
実質価格を計算してランキング化します。
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, asdict
from typing import Any

from config import CATEGORIES, FILTER_RULES

DEFAULT_RAKUTEN_API_ENDPOINT = (
    "https://openapi.rakuten.co.jp/ichibams/api/IchibaItem/Search/20260701"
)


@dataclass
class DealItem:
    """サイト掲載・X投稿に使う商品データ"""
    item_code: str
    category_id: str
    category_name: str
    category_icon: str
    title: str
    shop_name: str
    price: int
    point_rate: int
    effective_price: int
    saved_points: int
    review_average: float
    review_count: int
    url: str
    image_url: str
    caption: str
    # AI要約で埋めるフィールド
    short_title: str = ""
    summary_points: list[str] | None = None
    recommended_for: str = ""
    x_post_text: str = ""
    x_reply_text: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _extract_deal_rate(title: str, caption: str, api_point_rate: int) -> int:
    """
    商品名や説明文からスーパーDEALの還元率（例: 30%ポイントバック）を抽出し、
    APIのpointRateと比較して大きい方を採用します。
    """
    text = f"{title} {caption}"
    matches = re.findall(r"(\d{1,2})\s*[%％]\s*(?:ポイントバック|還元|DEAL)", text, re.IGNORECASE)
    extracted = max((int(m) for m in matches if 5 <= int(m) <= 50), default=0)
    return max(api_point_rate, extracted)


def _clean_image_url(raw_urls: list[Any]) -> str:
    """楽天の商品画像URLを高解像度版に整形します"""
    if not raw_urls:
        return ""
    first = raw_urls[0]
    url = first.get("imageUrl", "") if isinstance(first, dict) else str(first)
    # 末尾の ?_ex=128x128 を 400x400 に拡大して見やすくする
    return re.sub(r"\?_ex=\d+x\d+", "?_ex=400x400", url)


def _fetch_query(
    app_id: str,
    access_key: str,
    affiliate_id: str,
    keyword: str,
    hits: int = 15,
    referer: str = "",
) -> list[dict[str, Any]]:
    """楽天市場API（2026年新仕様 openapi.rakuten.co.jp）を1クエリ分呼び出します"""
    endpoint = os.environ.get("RAKUTEN_API_ENDPOINT", "").strip() or DEFAULT_RAKUTEN_API_ENDPOINT
    params = {
        "applicationId": app_id,
        "accessKey": access_key,
        "keyword": keyword,
        "hits": str(hits),
        "sort": "-reviewCount",  # レビュー件数順（売れ筋・人気順）
        "availability": "1",     # 販売中のみ
        "imageFlag": "1",        # 画像ありのみ
        "formatVersion": "2",
    }
    if affiliate_id:
        params["affiliateId"] = affiliate_id

    url = f"{endpoint}?{urllib.parse.urlencode(params)}"
    headers = {"User-Agent": "RakutenDealBot/2.0"}
    if referer:
        headers["Referer"] = referer
        parsed = urllib.parse.urlparse(referer)
        if parsed.scheme and parsed.netloc:
            headers["Origin"] = f"{parsed.scheme}://{parsed.netloc}"

    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data.get("Items", [])
    except urllib.error.HTTPError as e:
        print(f"[WARN] 楽天APIエラー ({e.code}) keyword='{keyword}': {e.reason}")
        return []
    except Exception as e:
        print(f"[WARN] 通信エラー keyword='{keyword}': {e}")
        return []


def fetch_deals(demo: bool = False) -> list[DealItem]:
    """全カテゴリの高還元商品を取得・フィルタリングして返します"""
    app_id = os.environ.get("RAKUTEN_APP_ID", "").strip()
    access_key = os.environ.get("RAKUTEN_ACCESS_KEY", "").strip()
    affiliate_id = os.environ.get("RAKUTEN_AFFILIATE_ID", "").strip()
    referer = (
        os.environ.get("RAKUTEN_REFERER", "").strip()
        or os.environ.get("SITE_URL", "").strip()
    )

    if demo or not app_id or not access_key:
        if not demo and (not app_id or not access_key):
            print("[INFO] RAKUTEN_APP_ID または RAKUTEN_ACCESS_KEY が未設定のため、デモデータで実行します。")
        return get_demo_items()

    all_items: list[DealItem] = []
    seen_codes: set[str] = set()

    for cat in CATEGORIES:
        cat_items: list[DealItem] = []
        for query in cat["queries"]:
            raw_items = _fetch_query(
                app_id=app_id,
                access_key=access_key,
                affiliate_id=affiliate_id,
                keyword=query,
                hits=FILTER_RULES["hits_per_query"],
                referer=referer,
            )
            # 楽天APIのレート制限（1秒1リクエスト）を遵守
            time.sleep(1.1)

            for raw in raw_items:
                item_code = raw.get("itemCode", "")
                if not item_code or item_code in seen_codes:
                    continue

                price = int(raw.get("itemPrice", 0))
                if price < FILTER_RULES.get("min_price", 1):
                    continue

                review_avg = float(raw.get("reviewAverage", 0.0))
                review_cnt = int(raw.get("reviewCount", 0))
                if (
                    review_avg < FILTER_RULES["min_review_average"]
                    or review_cnt < FILTER_RULES["min_review_count"]
                ):
                    continue

                title = raw.get("itemName", "").strip()
                caption = raw.get("itemCaption", "").strip()
                api_point_rate = int(raw.get("pointRate", 1))
                point_rate = _extract_deal_rate(title, caption, api_point_rate)

                saved_points = int(price * point_rate / 100)
                effective_price = price - saved_points

                # アフィリエイトID設定時は affiliateUrl が返る
                target_url = raw.get("affiliateUrl") or raw.get("itemUrl", "")
                image_url = _clean_image_url(raw.get("mediumImageUrls", []))

                deal = DealItem(
                    item_code=item_code,
                    category_id=cat["id"],
                    category_name=cat["name"],
                    category_icon=cat["icon"],
                    title=title,
                    shop_name=raw.get("shopName", ""),
                    price=price,
                    point_rate=point_rate,
                    effective_price=effective_price,
                    saved_points=saved_points,
                    review_average=review_avg,
                    review_count=review_cnt,
                    url=target_url,
                    image_url=image_url,
                    caption=caption[:500],
                )
                seen_codes.add(item_code)
                cat_items.append(deal)

        # ポイント還元率が高く、かつレビュー評価が高い順に並べる
        cat_items.sort(
            key=lambda x: (
                x.point_rate >= FILTER_RULES["min_point_rate"],
                x.point_rate,
                x.review_average,
                x.review_count,
            ),
            reverse=True,
        )
        all_items.extend(cat_items[: FILTER_RULES["max_items_per_category"]])

    return all_items


def get_demo_items() -> list[DealItem]:
    """APIキー未設定時・動作確認用のリアルなPC＆ガジェットサンプルデータ"""
    samples = [
        DealItem(
            item_code="demo-charging-001",
            category_id="charging",
            category_name="充電・バッテリー",
            category_icon="🔋",
            title="【ポイント20%還元】Anker Prime Power Bank 9600mAh 65W プラグ一体型 モバイルバッテリー USB-C 急速充電",
            shop_name="アンカー・ダイレクト楽天市場店",
            price=14990,
            point_rate=20,
            effective_price=11992,
            saved_points=2998,
            review_average=4.74,
            review_count=420,
            url="https://www.rakuten.co.jp/",
            image_url="",
            caption="コンセント一体型で最大65W出力に対応。ノートPCもスマホもこれ1台で急速充電できるコンパクトなハイブリッドモデル。",
        ),
        DealItem(
            item_code="demo-charging-002",
            category_id="charging",
            category_name="充電・バッテリー",
            category_icon="🔋",
            title="【スーパーDEAL 15%ポイントバック】CIO NovaPort TRIO II 67W 3ポート GaN 急速充電器 USB-C 超小型",
            shop_name="CIO楽天市場店",
            price=6580,
            point_rate=15,
            effective_price=5593,
            saved_points=987,
            review_average=4.68,
            review_count=890,
            url="https://www.rakuten.co.jp/",
            image_url="",
            caption="卵サイズで最大67W・3ポート同時充電に対応。電力を自動振り分けするNovaIntelligence搭載で出張やカフェ作業に最適。",
        ),
        DealItem(
            item_code="demo-desk-001",
            category_id="desk",
            category_name="キーボード・マウス・デスク",
            category_icon="⌨️",
            title="【ポイント15倍】ロジクール MX MASTER 3S ワイヤレスマウス 静音 8000DPI Bluetooth Logi Bolt対応",
            shop_name="ロジクール 公式ストア",
            price=16940,
            point_rate=15,
            effective_price=14399,
            saved_points=2541,
            review_average=4.79,
            review_count=1150,
            url="https://www.rakuten.co.jp/",
            image_url="",
            caption="定番ハイエンドマウスの静音モデル。MagSpeed電磁気スクロールホイールと最大3台マルチデバイス切替で作業効率が大幅アップ。",
        ),
        DealItem(
            item_code="demo-storage-001",
            category_id="storage",
            category_name="SSD・ストレージ・通信",
            category_icon="💾",
            title="【スーパーDEAL 20%ポイントバック】バッファロー 外付けSSD 1TB スティック型 USB3.2 Gen2 小型 PS5/PC対応",
            shop_name="バッファローダイレクト",
            price=13980,
            point_rate=20,
            effective_price=11184,
            saved_points=2796,
            review_average=4.65,
            review_count=2310,
            url="https://www.rakuten.co.jp/",
            image_url="",
            caption="ケーブル不要でPCやPS5に直挿しできる超小型スティック型SSD。読み込み最大600MB/sでバックアップやデータ移行が高速。",
        ),
        DealItem(
            item_code="demo-audio-001",
            category_id="audio_display",
            category_name="イヤホン・モニター・周辺機器",
            category_icon="🎧",
            title="【ポイント20%還元】Anker Soundcore Liberty 4 NC ワイヤレスイヤホン ウルトラノイズキャンセリング3.0 最大50時間再生",
            shop_name="アンカー・ダイレクト楽天市場店",
            price=12990,
            point_rate=20,
            effective_price=10392,
            saved_points=2598,
            review_average=4.71,
            review_count=1840,
            url="https://www.rakuten.co.jp/",
            image_url="",
            caption="コスパ最強クラスのノイキャン性能とLDACハイレゾ対応を両立。マルチポイント接続対応でPCとスマホの切り替えもスムーズ。",
        ),
        DealItem(
            item_code="demo-audio-002",
            category_id="audio_display",
            category_name="イヤホン・モニター・周辺機器",
            category_icon="🎧",
            title="【スーパーDEAL 15%ポイントバック】15.6インチ モバイルモニター フルHD IPS 非光沢 USB-Cケーブル1本接続 薄型軽量",
            shop_name="PC周辺機器ダイレクト",
            price=15800,
            point_rate=15,
            effective_price=13430,
            saved_points=2370,
            review_average=4.56,
            review_count=640,
            url="https://www.rakuten.co.jp/",
            image_url="",
            caption="USB-Cケーブル1本で映像出力と給電が可能。テレワークやカフェ作業のサブディスプレイとして手軽にデュアル画面を構築。",
        ),
    ]
    return samples
