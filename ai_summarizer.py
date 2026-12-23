"""
AI要約＆X投稿文生成モジュール（Gemini REST API 使用・外部ライブラリ不要）
GEMINI_API_KEY が未設定の場合でも、ルールベースで自然な紹介文を生成します。
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request

from config import X_CONFIG, get_rakuten_event_info
from rakuten_client import DealItem


def _build_x_texts(item: DealItem, body: str, site_url: str = "") -> tuple[str, str]:
    """
    シャドウバン対策（リプ欄リンク方式）とイベント日ブーストを考慮して、
    本ポスト（リンクなし）とリプライ（リンクあり）のテキストを組み立てます。
    """
    event_info = get_rakuten_event_info()
    prefix = f"{event_info['x_prefix']}\n" if event_info["is_event_day"] else ""
    tags = " ".join(X_CONFIG["hashtags"])

    if X_CONFIG.get("reply_link_mode", True):
        main_text = f"{prefix}{body}\n\n👇商品リンクはリプ欄へ\n{tags}"
        reply_lines = [
            "👇紹介した商品はこちら（PR）",
            item.url,
        ]
        if site_url:
            reply_lines.extend(["", "📋今日のお得まとめ一覧はこちら", site_url])
        reply_text = "\n".join(reply_lines)
        return main_text, reply_text

    link_line = (
        f"\n詳細・まとめはこちら👇\n{site_url}"
        if site_url
        else f"\n詳細はこちら👇\n{item.url}"
    )
    main_text = f"{prefix}{body}{link_line}\n\n{tags}"
    return main_text, ""


def _fallback_summarize(item: DealItem, site_url: str = "") -> DealItem:
    """APIキー未設定・エラー時のルールベース要約"""
    # タイトルから【...】を除去して短縮タイトルを作成
    clean = re.sub(r"【[^】]*】|\[[^\]]*\]", "", item.title).strip()
    item.short_title = clean[:42] + ("…" if len(clean) > 42 else "")

    item.summary_points = [
        f"ポイント{item.point_rate}%還元（{item.saved_points:,}pt相当）で、実質{item.effective_price:,}円のお買い得価格。",
        f"レビュー評価 ★{item.review_average:.2f}（{item.review_count:,}件）と購入者からの評価が高い定番ガジェット。",
        f"「{item.shop_name}」取り扱いの人気モデルをポイント高還元のタイミングで賢く入手可能。",
    ]
    item.recommended_for = "デスク環境やPC作業の快適さをコスパ良く上げたい方"

    body = (
        f"{item.category_icon} 本日の高還元ガジェット\n\n"
        f"{item.short_title}\n"
        f"💰 {item.price:,}円 → {item.point_rate}%還元で【実質{item.effective_price:,}円】\n"
        f"⭐ レビュー {item.review_average:.2f}（{item.review_count:,}件）"
    )
    item.x_post_text, item.x_reply_text = _build_x_texts(item, body, site_url)
    return item


def _call_gemini(prompt: str, api_key: str, model: str) -> str | None:
    """Gemini REST API を標準ライブラリのみで呼び出します"""
    endpoint = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model}:generateContent?key={api_key}"
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.4,
            "responseMimeType": "application/json",
        },
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        endpoint,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            candidates = body.get("candidates", [])
            if not candidates:
                return None
            parts = candidates[0].get("content", {}).get("parts", [])
            return parts[0].get("text", "") if parts else None
    except urllib.error.HTTPError as e:
        print(f"[WARN] Gemini APIエラー ({e.code}): {e.reason}")
        return None
    except Exception as e:
        print(f"[WARN] Gemini通信エラー: {e}")
        return None


def summarize_items(items: list[DealItem], site_url: str = "") -> list[DealItem]:
    """商品リストに対してAI要約とX投稿文を付与します"""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    model = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"

    if not api_key:
        print("[INFO] GEMINI_API_KEY が未設定のため、ルールベースで要約を生成します。")
        return [_fallback_summarize(item, site_url) for item in items]

    tags_str = " ".join(X_CONFIG["hashtags"])
    results: list[DealItem] = []

    for item in items:
        prompt = f"""
あなたはPC周辺機器・ガジェットに詳しいテック系メディアの編集者です。
以下の楽天市場の高還元ガジェットについて、ガジェット好きが一目で「これ買い時だな」と判断できる実用的な要約と、X（Twitter）用の自然な紹介文を作成してください。

【商品情報】
- カテゴリ: {item.category_name}
- 商品名: {item.title}
- ショップ名: {item.shop_name}
- 販売価格: {item.price:,}円
- ポイント還元率: {item.point_rate}%（約{item.saved_points:,}ポイント還元）
- 実質価格: 約{item.effective_price:,}円
- レビュー評価: ★{item.review_average:.2f}（{item.review_count:,}件）
- 商品説明: {item.caption}

【出力ルール】
必ず以下のJSON形式のみを出力してください。誇大表現や商品説明にないスペックは書かないこと。
{{
  "short_title": "35文字以内の分かりやすい短縮商品名（メーカー名・型番や特徴が分かるように）",
  "summary_points": [
    "おすすめポイント1（実質価格や還元ポイントのお得度、45文字以内）",
    "おすすめポイント2（スペック・使い勝手・デスク作業でのメリットなど、45文字以内）",
    "おすすめポイント3（レビュー評価の高さや定番モデルとしての安心感など、45文字以内）"
  ],
  "recommended_for": "どんな作業環境・用途の人におすすめか（30文字以内）",
  "x_post_body": "X用の自然なガジェット紹介文（URLとハッシュタグを除いて85文字以内。宣伝臭を抑え、絵文字は2個まで）"
}}
""".strip()

        raw_text = _call_gemini(prompt, api_key, model)
        if not raw_text:
            results.append(_fallback_summarize(item, site_url))
            continue

        try:
            parsed = json.loads(raw_text)
            item.short_title = str(parsed.get("short_title", "")).strip() or item.title[:35]
            points = parsed.get("summary_points", [])
            if isinstance(points, list) and len(points) >= 1:
                item.summary_points = [str(p).strip() for p in points[:3]]
            else:
                item.summary_points = _fallback_summarize(item, site_url).summary_points
            item.recommended_for = str(parsed.get("recommended_for", "")).strip()

            body = str(parsed.get("x_post_body", "")).strip()
            item.x_post_text, item.x_reply_text = _build_x_texts(item, body, site_url)
            results.append(item)
        except Exception as e:
            print(f"[WARN] AI応答のJSON解析に失敗したためフォールバックします: {e}")
            results.append(_fallback_summarize(item, site_url))

    return results
