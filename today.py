#!/usr/bin/env python3
import os
import sys
import datetime as dt
import html
import requests


def require_env(name: str) -> str:
    val = os.environ.get(name)
    if not val:
        print(f"Missing required environment variable: {name}", file=sys.stderr)
        raise SystemExit(2)
    return val


IMMICH_URL = require_env("IMMICH_URL").rstrip("/")
API_KEY = require_env("IMMICH_API_KEY")
OUT_DIR = os.environ.get("OUT_DIR", "/var/www/abbynet/today")
LIMIT = int(os.environ.get("LIMIT", "200"))

# For big libraries, you can set MAX_PAGES to > 1 (or 0 for "all pages")
MAX_PAGES = int(os.environ.get("MAX_PAGES", "1"))

today = dt.date.today()
month, day = today.month, today.day

headers = {"x-api-key": API_KEY}
search_url = f"{IMMICH_URL}/api/search/metadata"


def thumb_url(asset_id: str) -> str:
    # small thumbs for the grid
    return f"{IMMICH_URL}/api/assets/{asset_id}/thumbnail?size=thumbnail"


def preview_url(asset_id: str) -> str:
    # larger preview for lightbox
    return f"{IMMICH_URL}/api/assets/{asset_id}/thumbnail?size=preview"


def iso_to_dt(s: str) -> dt.datetime:
    # Normalize Z to +00:00 for fromisoformat
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def extract_dims(asset: dict) -> tuple[int, int]:
    """
    PhotoSwipe wants width/height. Immich often includes these under exifInfo.
    We try a few likely keys and fall back safely.
    """
    exif = asset.get("exifInfo") or {}

    w = (
        exif.get("exifImageWidth")
        or exif.get("imageWidth")
        or exif.get("width")
        or asset.get("width")
    )
    h = (
        exif.get("exifImageHeight")
        or exif.get("imageHeight")
        or exif.get("height")
        or asset.get("height")
    )

    try:
        w_i = int(w)
        h_i = int(h)
        if w_i > 0 and h_i > 0:
            return w_i, h_i
    except Exception:
        pass

    # Fallback: good enough to avoid PhotoSwipe errors
    return 2000, 1500


def fetch_assets() -> list[dict]:
    """
    Pull assets via /api/search/metadata.

    Note: Immich caps size at 1000, so we page.
    MAX_PAGES=1 is usually fine for testing.
    """
    all_items: list[dict] = []
    page = 1

    while True:
        body = {
            "page": page,
            "size": 1000,
            "withExif": True,
            "type": "IMAGE",
        }

        r = requests.post(search_url, json=body, headers=headers, timeout=60)

        if r.status_code >= 400:
            # Helpful when Immich returns schema errors
            print(f"HTTP {r.status_code} for {search_url}", file=sys.stderr)
            print(r.text[:2000], file=sys.stderr)

        r.raise_for_status()

        items = r.json().get("assets", {}).get("items", [])
        if not items:
            break

        all_items.extend(items)

        page += 1
        if MAX_PAGES > 0 and page > MAX_PAGES:
            break

    return all_items


items = fetch_assets()

matches: list[tuple[int, dict]] = []
for a in items:
    exif = a.get("exifInfo") or {}
    taken = exif.get("dateTimeOriginal") or a.get("fileCreatedAt") or a.get("createdAt")
    if not taken:
        continue

    taken_dt = iso_to_dt(taken)
    if taken_dt.month == month and taken_dt.day == day:
        matches.append((taken_dt.year, a))

matches.sort(key=lambda x: x[0], reverse=True)
matches = matches[:LIMIT]

os.makedirs(OUT_DIR, exist_ok=True)
out_path = os.path.join(OUT_DIR, "index.html")

title = f"On this day: {today.strftime('%B %d')}"
generated_at = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

parts: list[str] = []
parts.extend(
    [
        "<!doctype html>",
        "<html lang='en'>",
        "<head>",
        "<meta charset='utf-8'>",
        '<link rel="icon" href="/favicon.png">',
        "<meta name='viewport' content='width=device-width, initial-scale=1'>",
        f"<title>{html.escape(title)}</title>",
        "<link rel='stylesheet' href='https://unpkg.com/photoswipe@5/dist/photoswipe.css'>",
        '<link rel="preconnect" href="https://fonts.googleapis.com">',
	'<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>',
	'<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500&family=DM+Serif+Display&display=swap" rel="stylesheet">',
	"<link rel='stylesheet' href='today.css'>",
        "<style>",
        "body{font-family:system-ui, sans-serif; padding:16px;}",
        ".grid{display:flex; flex-wrap:wrap; gap:12px;}",
        ".card{width:180px;}",
        ".card img{width:100%; height:auto; border-radius:10px;}",
        ".year{font-size:14px; opacity:.8; margin-top:4px;}",
        ".pswp-link{display:block}",
        ".pswp-link img{cursor:zoom-in}",
        "</style>",
        "</head>",
        "<body>",
        f"<h1>{html.escape(title)}</h1>",
	'<p style="color:var(--muted); margin-top:-0.5rem;">A small archive of remembered days</p>',
        "<div class='grid'>",
    ]
)

for year, a in matches:
    asset_id = a["id"]
    w, h = extract_dims(a)

    parts.append("<div class='card'>")
    parts.append(
        f"<a class='pswp-link' "
        f"href='{html.escape(preview_url(asset_id))}' "
        f"data-pswp-width='{w}' data-pswp-height='{h}'>"
        f"<img loading='lazy' src='{html.escape(thumb_url(asset_id))}' alt=''>"
        f"</a>"
    )
    parts.append(f"<div class='year'>{year}</div>")
    parts.append("</div>")

parts.append("</div>")  # close grid

# PhotoSwipe init
parts.append(
    """
<script type="module">
  import PhotoSwipeLightbox from 'https://unpkg.com/photoswipe@5/dist/photoswipe-lightbox.esm.js';

  const lightbox = new PhotoSwipeLightbox({
    gallery: '.grid',
    children: 'a.pswp-link',
    pswpModule: () => import('https://unpkg.com/photoswipe@5/dist/photoswipe.esm.js')
  });

  lightbox.init();
</script>
"""
)
parts.append(
  f"<footer class='generated'>Generated at {html.escape(generated_at)}</footer>"
)
parts.extend(["</body>", "</html>"])

with open(out_path, "w", encoding="utf-8") as f:
    f.write("\n".join(parts))

print(f"Wrote {out_path} with {len(matches)} item(s).")

