"""Generates dark and light 4x3 terminal brand showcase SVGs from assets/my-logos."""
import base64
import io
import os
import re
import sys
from html import escape

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "api"))
from _github import THEMES  # noqa: E402

LOGOS_DIR = os.path.join(ROOT, "assets", "my-logos")

# Ordered by visual proportion for a balanced 4x3 layout:
# Row 1: Wide wordmarks | Row 2: Medium horizontal | Row 3: Compact emblems
BRANDS = [
    {"file": "instivra-logo.png", "name": "Instivra"},
    {"file": "bee-logo.png", "name": "Bee2Bix"},
    {"file": "Doc-Talk.png", "name": "DocTalk"},
    {"file": "MedixGo-logo.png", "name": "MedixGo"},
    {"file": "NeuroVista.png", "name": "NeuroVista"},
    {"file": "drive_mart-logo.png", "name": "Drive Mart"},
    {"file": "quickstay.png", "name": "Quick Stay", "recolor_white": True},
    {"file": "mylogo.png", "name": "Trendzide"},
    {"file": "lms_logo.svg", "name": "EduLanka", "viewbox": "11 7 334 280"},
    {"file": "blog_logo.svg", "name": "Nexlify", "viewbox": "101 2 269 299"},
    {"file": "Voygo.png", "name": "Voygo"},
    {"file": "my_logo.png", "name": "Finance Tracker"},
]

STAGE_THEMES = {
    "dark": {
        "stage": "#f3f8f5",
        "stage_border": "#cde0d3",
        "stage_border_op": "0.45",
    },
    "light": {
        "stage": "#fafdfb",
        "stage_border": "#e1efe6",
        "stage_border_op": "1",
    },
}


def recolor_white_to_dark(im, target_rgb=(22, 42, 32)):
    """Recolor white/light-neutral strokes to dark ink while keeping colored accents intact."""
    arr = np.array(im, dtype=np.float32)
    r, g, b, a = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2], arr[:, :, 3]
    cmax = np.maximum(np.maximum(r, g), b)
    cmin = np.minimum(np.minimum(r, g), b)
    sat = cmax - cmin
    lum = 0.299 * r + 0.587 * g + 0.114 * b

    # Weight 0..1 for how white/neutral each pixel is
    bright_w = np.clip((lum - 165.0) / 55.0, 0.0, 1.0)
    neutral_w = np.clip((45.0 - sat) / 25.0, 0.0, 1.0)
    w = bright_w * neutral_w

    arr[:, :, 0] = r * (1.0 - w) + target_rgb[0] * w
    arr[:, :, 1] = g * (1.0 - w) + target_rgb[1] * w
    arr[:, :, 2] = b * (1.0 - w) + target_rgb[2] * w
    arr[:, :, 3] = a
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")


def prepare_png(path, recolor_white=False, max_w=332, max_h=140):
    """Tight-crop transparent padding, optionally fix white-only art, and encode retina PNG."""
    im = Image.open(path).convert("RGBA")
    arr = np.array(im)
    alpha = arr[:, :, 3]
    ys, xs = np.where(alpha > 12)
    if len(xs) > 0:
        pad = 2
        x0 = max(0, int(xs.min()) - pad)
        y0 = max(0, int(ys.min()) - pad)
        x1 = min(im.width, int(xs.max()) + 1 + pad)
        y1 = min(im.height, int(ys.max()) + 1 + pad)
        im = im.crop((x0, y0, x1, y1))

    if recolor_white:
        im = recolor_white_to_dark(im)

    scale = min(max_w / im.width, max_h / im.height, 1.0)
    new_w = max(1, int(round(im.width * scale)))
    new_h = max(1, int(round(im.height * scale)))
    if (new_w, new_h) != im.size:
        im = im.resize((new_w, new_h), Image.LANCZOS)

    buf = io.BytesIO()
    im.save(buf, format="PNG", optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}", new_w / new_h


def prepare_svg(path, viewbox=None):
    """Ensure embedded SVG has an explicit tight viewBox so it scales cleanly without clipping."""
    raw = open(path, encoding="utf-8").read()
    ratio = 1.0
    if viewbox:
        parts = [float(v) for v in viewbox.split()]
        ratio = parts[2] / parts[3]
        if "viewBox=" in raw:
            raw = re.sub(r'viewBox="[^"]+"', f'viewBox="{viewbox}"', raw, count=1)
        else:
            raw = re.sub(r"<svg\b", f'<svg viewBox="{viewbox}"', raw, count=1)
    else:
        m = re.search(r'width="([\d.]+)".*?height="([\d.]+)"', raw, re.S)
        if m:
            w, h = float(m.group(1)), float(m.group(2))
            ratio = w / h
            if "viewBox=" not in raw:
                raw = re.sub(r"<svg\b", f'<svg viewBox="0 0 {w:g} {h:g}"', raw, count=1)

    b64 = base64.b64encode(raw.encode("utf-8")).decode("ascii")
    return f"data:image/svg+xml;base64,{b64}", ratio


def load_brands():
    prepared = []
    for item in BRANDS:
        path = os.path.join(LOGOS_DIR, item["file"])
        if item["file"].lower().endswith(".svg"):
            uri, ratio = prepare_svg(path, viewbox=item.get("viewbox"))
        else:
            uri, ratio = prepare_png(path, recolor_white=item.get("recolor_white", False))
        prepared.append({**item, "uri": uri, "ratio": ratio})
    return prepared


def render_brands_svg(brands, theme="dark"):
    th = THEMES[theme]
    st = STAGE_THEMES[theme]
    d1, d2, d3 = th["dots"]

    width = 880
    header_h = 42
    pad_x = 18
    pad_top = 16
    pad_bot = 18
    gap_x = 12
    gap_y = 12
    cols = 4
    rows = (len(brands) + cols - 1) // cols
    card_w = (width - 2 * pad_x - (cols - 1) * gap_x) // cols  # 202
    card_h = 128
    height = header_h + pad_top + rows * card_h + (rows - 1) * gap_y + pad_bot  # 484

    stage_x, stage_y, stage_w, stage_h = 8, 8, card_w - 16, 86
    logo_max_w, logo_max_h = stage_w - 28, stage_h - 22  # 158 x 64

    cards_svg = []
    for idx, b in enumerate(brands):
        col = idx % cols
        row = idx // cols
        x = pad_x + col * (card_w + gap_x)
        y = header_h + pad_top + row * (card_h + gap_y)
        delay = 0.08 + idx * 0.06

        # Optical fit inside the stage area
        r = b["ratio"]
        if r >= logo_max_w / logo_max_h:
            lw = logo_max_w
            lh = lw / r
        else:
            lh = logo_max_h
            lw = lh * r
        lx = stage_x + (stage_w - lw) / 2
        ly = stage_y + (stage_h - lh) / 2

        label = escape(b["name"])
        num = f"{idx + 1:02d}"
        cards_svg.append(
            f'<g transform="translate({x} {y})">'
            f'<g class="c" style="animation-delay:{delay:.2f}s">'
            f'<rect width="{card_w}" height="{card_h}" rx="8" fill="{th["card"]}" stroke="{th["card_border"]}"/>'
            f'<rect x="{stage_x}" y="{stage_y}" width="{stage_w}" height="{stage_h}" rx="5" '
            f'fill="{st["stage"]}" stroke="{st["stage_border"]}" stroke-opacity="{st["stage_border_op"]}"/>'
            f'<image x="{lx:.1f}" y="{ly:.1f}" width="{lw:.1f}" height="{lh:.1f}" '
            f'preserveAspectRatio="xMidYMid meet" href="{b["uri"]}"/>'
            f'<circle cx="16" cy="111" r="2.5" fill="{th["accent"]}"/>'
            f'<text x="25" y="115" class="name">{label}</text>'
            f'<text x="{card_w - 10}" y="115" class="idx">{num}</text>'
            f"</g></g>"
        )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}">\n'
        "<style>"
        f"text{{font-family:ui-monospace,Menlo,Consolas,monospace;fill:{th['text']}}}"
        f".hdr{{font-size:11.5px;fill:{th['dim']}}}"
        f".cnt{{font-size:11.5px;fill:{th['dim']};text-anchor:end}}"
        f".name{{font-size:11.5px;font-weight:700;fill:{th['strong']}}}"
        f".idx{{font-size:10px;fill:{th['dim']};text-anchor:end}}"
        ".c{opacity:0;animation:in .4s ease-out forwards}"
        ".pulse{animation:pulse 2.2s ease-in-out infinite}"
        "@keyframes in{to{opacity:1}}"
        "@keyframes pulse{0%,100%{opacity:1}50%{opacity:.35}}"
        "@media (prefers-reduced-motion:reduce){.c{opacity:1;animation:none}.pulse{animation:none}}"
        "</style>\n"
        f'<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="10" fill="{th["bg"]}" stroke="{th["border"]}"/>\n'
        # Terminal header bar
        f'<circle cx="24" cy="21" r="4" fill="{d1}"/>'
        f'<circle cx="38" cy="21" r="4" fill="{d2}"/>'
        f'<circle cx="52" cy="21" r="4" fill="{d3}"/>\n'
        '<text x="68" y="25" class="hdr">widushan@projects:~/brands — grid</text>\n'
        f'<text x="{width - 18}" y="25" class="cnt"><tspan fill="{th["accent"]}" class="pulse">● </tspan>{len(brands)} BRANDS</text>\n'
        f'<path d="M0 {header_h}H{width}" stroke="{th["divider"]}"/>\n'
        + "\n".join(cards_svg)
        + "\n</svg>\n"
    )


def main():
    brands = load_brands()
    for theme, fname in (("dark", "brands.svg"), ("light", "brands-light.svg")):
        out_path = os.path.join(ROOT, "assets", fname)
        svg = render_brands_svg(brands, theme=theme)
        with open(out_path, "w", encoding="utf-8") as fh:
            fh.write(svg)
        print(f"Wrote {out_path} ({len(svg):,} bytes)")


if __name__ == "__main__":
    main()
