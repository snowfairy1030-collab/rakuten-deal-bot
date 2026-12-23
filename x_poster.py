"""
X（Twitter）API v2 自動投稿モジュール（外部ライブラリ不要・OAuth 1.0a 実装）
重複投稿を防ぐため、投稿済みの item_code を data/posted_history.json に記録します。
"""

from __future__ import annotations

import base64
import csv
import hashlib
import hmac
import json
import os
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime

from config import DATA_DIR, JST, X_CONFIG, get_rakuten_event_info
from rakuten_client import DealItem

X_TWEET_ENDPOINT = "https://api.twitter.com/2/tweets"
HISTORY_FILE = DATA_DIR / "posted_history.json"
POST_LOG_FILE = DATA_DIR / "post_log.csv"
DRAFTS_FILE = DATA_DIR / "daily_drafts.txt"


def _load_history() -> list[str]:
    if not HISTORY_FILE.exists():
        return []
    try:
        data = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        return list(data) if isinstance(data, list) else []
    except Exception:
        return []


def _save_history(codes: list[str]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    # 直近200件だけ保持してファイル肥大化を防ぐ
    HISTORY_FILE.write_text(
        json.dumps(codes[-200:], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _percent_encode(s: str) -> str:
    return urllib.parse.quote(str(s), safe="~")


def _build_oauth1_header(
    method: str,
    url: str,
    api_key: str,
    api_secret: str,
    access_token: str,
    access_token_secret: str,
) -> str:
    """X API v2 用の OAuth 1.0a Authorization ヘッダーを生成します"""
    oauth_params = {
        "oauth_consumer_key": api_key,
        "oauth_nonce": secrets.token_hex(16),
        "oauth_signature_method": "HMAC-SHA1",
        "oauth_timestamp": str(int(time.time())),
        "oauth_token": access_token,
        "oauth_version": "1.0",
    }
    param_str = "&".join(
        f"{_percent_encode(k)}={_percent_encode(v)}"
        for k, v in sorted(oauth_params.items())
    )
    base_str = "&".join(
        [method.upper(), _percent_encode(url), _percent_encode(param_str)]
    )
    signing_key = f"{_percent_encode(api_secret)}&{_percent_encode(access_token_secret)}"
    digest = hmac.new(
        signing_key.encode("utf-8"),
        base_str.encode("utf-8"),
        hashlib.sha1,
    ).digest()
    oauth_params["oauth_signature"] = base64.b64encode(digest).decode("utf-8")

    header_parts = ", ".join(
        f'{_percent_encode(k)}="{_percent_encode(v)}"'
        for k, v in sorted(oauth_params.items())
    )
    return f"OAuth {header_parts}"


def _post_tweet(text: str, reply_to_tweet_id: str | None = None) -> str | None:
    """X API v2 でポストを送信し、成功時は tweet_id を返します"""
    api_key = os.environ.get("X_API_KEY", "").strip()
    api_secret = os.environ.get("X_API_SECRET", "").strip()
    access_token = os.environ.get("X_ACCESS_TOKEN", "").strip()
    access_token_secret = os.environ.get("X_ACCESS_TOKEN_SECRET", "").strip()

    if not all([api_key, api_secret, access_token, access_token_secret]):
        print("[INFO] X APIキーが未設定のため、実投稿をスキップします。")
        return None

    auth_header = _build_oauth1_header(
        "POST",
        X_TWEET_ENDPOINT,
        api_key,
        api_secret,
        access_token,
        access_token_secret,
    )
    payload_dict: dict[str, object] = {"text": text}
    if reply_to_tweet_id:
        payload_dict["reply"] = {"in_reply_to_tweet_id": reply_to_tweet_id}

    payload = json.dumps(payload_dict).encode("utf-8")
    req = urllib.request.Request(
        X_TWEET_ENDPOINT,
        data=payload,
        headers={
            "Authorization": auth_header,
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            tweet_id = str(body.get("data", {}).get("id", "")).strip()
            kind = "リプライ" if reply_to_tweet_id else "本ポスト"
            print(f"[OK] Xへの{kind}投稿に成功しました (tweet_id={tweet_id})")
            return tweet_id or None
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="ignore")
        print(f"[ERROR] X投稿エラー ({e.code}): {err_body}")
        return None
    except Exception as e:
        print(f"[ERROR] X投稿通信エラー: {e}")
        return None


def _append_post_log(
    item: DealItem,
    event_name: str,
    tweet_id: str,
    reply_tweet_id: str,
) -> None:
    """投稿実績をCSVに追記します（どのカテゴリ・時間帯が伸びるかの分析用）"""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    is_new = not POST_LOG_FILE.exists()
    with POST_LOG_FILE.open("a", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        if is_new:
            writer.writerow([
                "posted_at_jst",
                "event_name",
                "category_id",
                "category_name",
                "item_code",
                "short_title",
                "price",
                "point_rate",
                "effective_price",
                "tweet_id",
                "reply_tweet_id",
            ])
        writer.writerow([
            datetime.now(JST).strftime("%Y-%m-%d %H:%M:%S"),
            event_name,
            item.category_id,
            item.category_name,
            item.item_code,
            item.short_title or item.title[:40],
            item.price,
            item.point_rate,
            item.effective_price,
            tweet_id,
            reply_tweet_id,
        ])


def _export_manual_drafts(items: list[DealItem], event_name: str) -> None:
    """
    1日30分の手動ブースト（固定ポスト・セール日の一言追加など）に使える
    コピペ用下書き上位5件を data/daily_drafts.txt に保存します。
    """
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    now_str = datetime.now(JST).strftime("%Y-%m-%d %H:%M")
    header_event = f"（イベント: {event_name}）" if event_name else ""
    lines = [
        f"=== 手動ブースト用 X投稿下書き（{now_str} 生成）{header_event} ===",
        "※気になる商品に自分の感想を一言足して投稿すると、クリック率がさらに上がります。",
        "",
    ]
    for idx, item in enumerate(items[:5], start=1):
        lines.append(f"【候補 {idx}】{item.category_name} / {item.point_rate}%還元 / 実質{item.effective_price:,}円")
        lines.append("--- 本ポスト ---")
        lines.append(item.x_post_text)
        if item.x_reply_text:
            lines.append("--- リプライ（リンク用） ---")
            lines.append(item.x_reply_text)
        lines.append("")
    DRAFTS_FILE.write_text("\n".join(lines), encoding="utf-8")


def post_top_deals(items: list[DealItem], dry_run: bool = True) -> None:
    """未投稿の中で最も還元率・お得度が高い商品をピックアップしてXに投稿します"""
    if not items:
        return

    event_info = get_rakuten_event_info()
    is_event_day = bool(event_info["is_event_day"])
    event_name = str(event_info["event_name"])

    history = _load_history()
    candidates = [i for i in items if i.item_code not in history]
    if not candidates:
        candidates = list(items)

    # 還元率 × 節約ポイント額が高い順（目玉商品）を選ぶ
    candidates.sort(
        key=lambda x: (x.point_rate, x.saved_points, x.review_average),
        reverse=True,
    )

    # 手動ブースト用の下書きファイルも毎回最新化
    _export_manual_drafts(candidates, event_name)
    print(f"[INFO] 手動投稿用の下書きを保存しました: {DRAFTS_FILE}")

    max_posts = (
        int(X_CONFIG.get("max_posts_on_event_day", 2))
        if is_event_day
        else int(X_CONFIG.get("max_posts_per_run", 1))
    )
    if is_event_day:
        print(f"[INFO] イベント日（{event_name}）のため、投稿枠を {max_posts} 件にブーストします。")

    targets = candidates[:max_posts]

    for idx, item in enumerate(targets):
        print(f"\n--- X投稿プレビュー ({idx + 1}/{len(targets)}) ---")
        print("[本ポスト]")
        print(item.x_post_text)
        if item.x_reply_text:
            print("\n[リプライ（リンク）]")
            print(item.x_reply_text)
        print("--------------------------------")

        if dry_run:
            print("[INFO] ドライランのためXには投稿していません（--post-x で実投稿）。")
            continue

        tweet_id = _post_tweet(item.x_post_text)
        if not tweet_id:
            continue

        reply_tweet_id = ""
        if X_CONFIG.get("reply_link_mode", True) and item.x_reply_text:
            time.sleep(3)
            reply_id = _post_tweet(item.x_reply_text, reply_to_tweet_id=tweet_id)
            reply_tweet_id = reply_id or ""

        history.append(item.item_code)
        _save_history(history)
        _append_post_log(item, event_name, tweet_id, reply_tweet_id)

        if idx + 1 < len(targets):
            time.sleep(5)
