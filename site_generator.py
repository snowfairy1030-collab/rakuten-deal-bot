"""
静的Webサイト生成モジュール
取得・AI要約済みの商品リストから、スマホ・PC対応のレスポンシブHTML（docs/index.html）を
自動生成します。GitHub Pages / Cloudflare Pages でそのまま無料公開できます。
"""

from __future__ import annotations

import html
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path

from config import CATEGORIES, DATA_DIR, DOCS_DIR, JST, SITE_CONFIG, get_rakuten_event_info
from rakuten_client import DealItem


def _render_card(item: DealItem) -> str:
    """1商品分のHTMLカードを生成します"""
    esc = html.escape
    title = esc(item.short_title or item.title)
    full_title = esc(item.title)
    shop = esc(item.shop_name)
    url = esc(item.url)
    cat_id = esc(item.category_id)
    cat_label = esc(f"{item.category_icon} {item.category_name}")

    if item.image_url:
        img_html = (
            f'<img src="{esc(item.image_url)}" alt="{title}" loading="lazy">'
        )
    else:
        img_html = (
            f'<div class="img-placeholder">'
            f'<span class="placeholder-icon">{esc(item.category_icon)}</span>'
            f'<span class="placeholder-text">DEMO IMAGE</span>'
            f'</div>'
        )

    points_html = ""
    if item.summary_points:
        li_items = "".join(f"<li>{esc(p)}</li>" for p in item.summary_points)
        points_html = f'<ul class="summary-list">{li_items}</ul>'

    rec_html = ""
    if item.recommended_for:
        rec_html = (
            f'<div class="recommended-for">'
            f'<span>👤 こんな人におすすめ：</span>{esc(item.recommended_for)}'
            f'</div>'
        )

    return f"""
    <article class="card" data-category="{cat_id}">
      <div class="card-media">
        <span class="badge-rate">{item.point_rate}%還元</span>
        <span class="badge-cat">{cat_label}</span>
        <a href="{url}" target="_blank" rel="noopener noreferrer sponsored">
          {img_html}
        </a>
      </div>
      <div class="card-body">
        <div class="shop-row">
          <span class="shop-name">{shop}</span>
          <span class="review">★{item.review_average:.2f} <small>({item.review_count:,}件)</small></span>
        </div>
        <h2 class="card-title" title="{full_title}">
          <a href="{url}" target="_blank" rel="noopener noreferrer sponsored">{title}</a>
        </h2>
        <div class="price-box">
          <div class="price-main">
            <span class="effective-label">実質</span>
            <span class="effective-price">¥{item.effective_price:,}</span>
          </div>
          <div class="price-sub">
            販売価格 ¥{item.price:,} ／ <strong>+{item.saved_points:,}pt還元</strong>
          </div>
        </div>
        {points_html}
        {rec_html}
        <a class="cta-btn" href="{url}" target="_blank" rel="noopener noreferrer sponsored">
          楽天市場で詳細を見る（PR）→
        </a>
      </div>
    </article>
    """


def generate_site(items: list[DealItem]) -> Path:
    """docs/index.html と data/latest_deals.json を出力します"""
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    now_jst = datetime.now(JST)
    updated_str = now_jst.strftime("%Y年%m月%d日 %H:%M 更新")
    event_info = get_rakuten_event_info(now_jst)
    event_banner_html = ""
    if event_info["is_event_day"]:
        event_banner_html = (
            f'<div class="event-banner">{html.escape(str(event_info["site_banner"]))}</div>'
        )

    # JSONデータ保存（後からの分析やRSS生成にも活用可能）
    json_path = DATA_DIR / "latest_deals.json"
    json_payload = {
        "updated_at": now_jst.isoformat(),
        "count": len(items),
        "items": [item.to_dict() for item in items],
    }
    json_path.write_text(
        json.dumps(json_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    # カテゴリフィルタボタン生成
    filter_buttons = [
        f'<button class="filter-btn active" data-filter="all">すべて ({len(items)})</button>'
    ]
    for cat in CATEGORIES:
        cnt = sum(1 for i in items if i.category_id == cat["id"])
        if cnt > 0:
            filter_buttons.append(
                f'<button class="filter-btn" data-filter="{html.escape(cat["id"])}">'
                f'{html.escape(cat["icon"])} {html.escape(cat["name"])} ({cnt})'
                f"</button>"
            )

    cards_html = "\n".join(_render_card(item) for item in items)
    if not cards_html:
        cards_html = '<p class="empty-msg">現在表示できるお得商品がありません。次回の自動更新をお待ちください。</p>'

    html_content = f"""<!DOCTYPE html>
<html lang="ja">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{html.escape(SITE_CONFIG["title"])}</title>
  <meta name="description" content="{html.escape(SITE_CONFIG["description"])}">
  <style>
    :root {{
      --bg: #f1f5f9;
      --card: #ffffff;
      --text: #0f172a;
      --muted: #64748b;
      --accent: #2563eb;
      --accent-dark: #1d4ed8;
      --deal-badge: #dc2626;
      --highlight: #eff6ff;
      --border: #e2e8f0;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Hiragino Kaku Gothic ProN", "Yu Gothic", sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.6;
    }}
    header {{
      background: linear-gradient(135deg, #0f172a 0%, #1e3a8a 100%);
      color: #fff;
      padding: 28px 16px 24px;
      text-align: center;
    }}
    header h1 {{
      margin: 0 0 8px;
      font-size: clamp(1.35rem, 3vw, 1.9rem);
      letter-spacing: 0.02em;
    }}
    header p {{
      margin: 0 auto 12px;
      max-width: 680px;
      font-size: 0.92rem;
      opacity: 0.95;
    }}
    .updated-badge {{
      display: inline-block;
      background: rgba(255,255,255,0.2);
      padding: 4px 12px;
      border-radius: 999px;
      font-size: 0.8rem;
      font-weight: 600;
    }}
    .pr-bar {{
      background: #fffbeb;
      border-bottom: 1px solid #fde68a;
      color: #92400e;
      font-size: 0.78rem;
      text-align: center;
      padding: 8px 16px;
    }}
    main {{
      max-width: 1120px;
      margin: 24px auto 48px;
      padding: 0 16px;
    }}
    .filters {{
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      justify-content: center;
      margin-bottom: 24px;
    }}
    .filter-btn {{
      border: 1px solid var(--border);
      background: #fff;
      color: var(--text);
      padding: 8px 14px;
      border-radius: 999px;
      font-size: 0.88rem;
      font-weight: 600;
      cursor: pointer;
      transition: all 0.15s ease;
    }}
    .filter-btn:hover {{
      border-color: var(--accent);
      color: var(--accent);
    }}
    .filter-btn.active {{
      background: var(--accent);
      border-color: var(--accent);
      color: #fff;
    }}
    .grid {{
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(310px, 1fr));
      gap: 20px;
    }}
    .card {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 14px;
      overflow: hidden;
      display: flex;
      flex-direction: column;
      box-shadow: 0 2px 8px rgba(0,0,0,0.04);
      transition: transform 0.15s ease, box-shadow 0.15s ease;
    }}
    .card:hover {{
      transform: translateY(-2px);
      box-shadow: 0 8px 20px rgba(0,0,0,0.08);
    }}
    .card.hidden {{ display: none; }}
    .card-media {{
      position: relative;
      height: 210px;
      background: #f9fafb;
      display: flex;
      align-items: center;
      justify-content: center;
      overflow: hidden;
      border-bottom: 1px solid var(--border);
    }}
    .card-media img {{
      max-width: 100%;
      max-height: 100%;
      object-fit: contain;
      padding: 12px;
    }}
    .img-placeholder {{
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      color: var(--muted);
    }}
    .placeholder-icon {{ font-size: 3rem; }}
    .placeholder-text {{ font-size: 0.75rem; font-weight: 700; letter-spacing: 0.08em; margin-top: 4px; }}
    .badge-rate {{
      position: absolute;
      top: 10px;
      left: 10px;
      background: var(--deal-badge);
      color: #fff;
      font-weight: 800;
      font-size: 0.85rem;
      padding: 4px 10px;
      border-radius: 8px;
      box-shadow: 0 2px 6px rgba(220,38,38,0.3);
    }}
    .badge-cat {{
      position: absolute;
      bottom: 10px;
      right: 10px;
      background: rgba(31,41,55,0.82);
      color: #fff;
      font-size: 0.72rem;
      padding: 3px 8px;
      border-radius: 6px;
    }}
    .card-body {{
      padding: 16px;
      display: flex;
      flex-direction: column;
      flex: 1;
    }}
    .shop-row {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-size: 0.78rem;
      color: var(--muted);
      margin-bottom: 6px;
    }}
    .review {{ color: #d97706; font-weight: 700; }}
    .review small {{ color: var(--muted); font-weight: 400; }}
    .card-title {{
      margin: 0 0 12px;
      font-size: 1rem;
      line-height: 1.45;
    }}
    .card-title a {{
      color: var(--text);
      text-decoration: none;
    }}
    .card-title a:hover {{ color: var(--accent); text-decoration: underline; }}
    .price-box {{
      background: var(--highlight);
      border: 1px solid #bfdbfe;
      border-radius: 10px;
      padding: 10px 12px;
      margin-bottom: 12px;
    }}
    .price-main {{
      display: flex;
      align-items: baseline;
      gap: 6px;
    }}
    .effective-label {{
      font-size: 0.8rem;
      font-weight: 700;
      color: var(--accent);
    }}
    .effective-price {{
      font-size: 1.45rem;
      font-weight: 800;
      color: var(--accent);
    }}
    .price-sub {{
      font-size: 0.78rem;
      color: var(--muted);
      margin-top: 2px;
    }}
    .price-sub strong {{ color: var(--deal-badge); }}
    .summary-list {{
      margin: 0 0 12px;
      padding-left: 18px;
      font-size: 0.85rem;
      color: #374151;
    }}
    .summary-list li {{ margin-bottom: 4px; }}
    .recommended-for {{
      font-size: 0.8rem;
      background: #f3f4f6;
      padding: 8px 10px;
      border-radius: 8px;
      margin-bottom: 14px;
      color: #374151;
    }}
    .recommended-for span {{ font-weight: 700; }}
    .cta-btn {{
      margin-top: auto;
      display: block;
      text-align: center;
      background: var(--accent);
      color: #fff;
      text-decoration: none;
      font-weight: 700;
      font-size: 0.92rem;
      padding: 11px 14px;
      border-radius: 10px;
      transition: background 0.15s ease;
    }}
    .cta-btn:hover {{ background: var(--accent-dark); }}
    footer {{
      text-align: center;
      padding: 24px 16px 40px;
      font-size: 0.8rem;
      color: var(--muted);
      border-top: 1px solid var(--border);
      background: #fff;
    }}
    footer a {{ color: var(--muted); }}
    .empty-msg {{
      grid-column: 1 / -1;
      text-align: center;
      padding: 48px 16px;
      color: var(--muted);
    }}
    .event-banner {{
      max-width: 900px;
      margin: 14px auto 0;
      padding: 10px 16px;
      background: #fef3c7;
      color: #92400e;
      border: 1px solid #f59e0b;
      border-radius: 10px;
      font-weight: 700;
      font-size: 0.9rem;
    }}
  </style>
</head>
<body>
  <header>
    <h1>{html.escape(SITE_CONFIG["short_title"])}</h1>
    <p>{html.escape(SITE_CONFIG["description"])}</p>
    {event_banner_html}
    <span class="updated-badge">🕒 {updated_str}</span>
  </header>
  <div class="pr-bar">{html.escape(SITE_CONFIG["pr_notice"])}</div>

  <main>
    <div class="filters">
      {"".join(filter_buttons)}
    </div>
    <section class="grid" id="deal-grid">
      {cards_html}
    </section>
  </main>

  <footer>
    <p>Supported by <a href="https://developers.rakuten.com/" target="_blank" rel="noopener noreferrer">Rakuten Developers</a></p>
    <p>&copy; {now_jst.year} {html.escape(SITE_CONFIG["short_title"])}</p>
  </footer>

  <script>
    const buttons = document.querySelectorAll('.filter-btn');
    const cards = document.querySelectorAll('.card');
    buttons.forEach(btn => {{
      btn.addEventListener('click', () => {{
        buttons.forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        const filter = btn.dataset.filter;
        cards.forEach(card => {{
          if (filter === 'all' || card.dataset.category === filter) {{
            card.classList.remove('hidden');
          }} else {{
            card.classList.add('hidden');
          }}
        }});
      }});
    }});
  </script>
</body>
</html>
"""

    index_path = DOCS_DIR / "index.html"
    index_path.write_text(html_content, encoding="utf-8")
    return index_path
