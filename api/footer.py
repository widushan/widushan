"""Vercel serverless endpoint: live terminal footer with latest active repo, Sri Lanka time, and mascot."""
from http.server import BaseHTTPRequestHandler
import base64
import os
import sys
import urllib.request
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _github import USER, fetch_latest_project, load_mascot_b64, render_footer_svg


def get_mascot_b64():
    data = load_mascot_b64()
    if data:
        return data
    url = f"https://raw.githubusercontent.com/{USER}/{USER}/main/assets/mascot.png"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "widushan-profile"})
        return base64.b64encode(urllib.request.urlopen(req, timeout=5).read()).decode("ascii")
    except Exception:
        return ""


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            theme = parse_qs(urlparse(self.path).query).get("theme", ["dark"])[0]
            project = fetch_latest_project()
            svg = render_footer_svg(project, get_mascot_b64(), theme=theme).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "image/svg+xml; charset=utf-8")
            self.send_header("Cache-Control", "public, max-age=60, s-maxage=60, stale-while-revalidate=300")
            self.send_header("Content-Length", str(len(svg)))
            self.end_headers()
            self.wfile.write(svg)
        except Exception as err:
            body = f"footer error: {err}".encode("utf-8")
            self.send_response(500)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
