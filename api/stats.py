"""Vercel serverless endpoint: live GitHub stats + cached accurate languages SVG."""
from http.server import BaseHTTPRequestHandler
import json
import os
import sys
import urllib.request
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _github import USER, fetch_profile_stats, load_cached_languages, render_stats_svg


def get_languages():
    langs, analysed = load_cached_languages()
    if langs:
        return langs, analysed
    # Fallback to raw GitHub file if local bundle did not include assets/languages.json
    url = f"https://raw.githubusercontent.com/{USER}/{USER}/main/assets/languages.json"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "widushan-profile"})
        data = json.load(urllib.request.urlopen(req, timeout=5))
        return (
            {(item["name"], item["color"]): item["bytes"] for item in data.get("languages", [])},
            data.get("analysed", 0),
        )
    except Exception:
        return {}, 0


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            theme = parse_qs(urlparse(self.path).query).get("theme", ["dark"])[0]
            stats = fetch_profile_stats()
            langs, analysed = get_languages()
            svg = render_stats_svg(stats, langs, analysed, theme=theme).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "image/svg+xml; charset=utf-8")
            self.send_header("Cache-Control", "public, max-age=60, s-maxage=60, stale-while-revalidate=300")
            self.send_header("Content-Length", str(len(svg)))
            self.end_headers()
            self.wfile.write(svg)
        except Exception as err:
            body = f"stats error: {err}".encode("utf-8")
            self.send_response(500)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
