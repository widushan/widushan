"""Vercel serverless endpoint: live GitHub contribution heatmap SVG."""
from http.server import BaseHTTPRequestHandler
import os
import sys
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _github import fetch_heatmap, render_heatmap_svg


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            theme = parse_qs(urlparse(self.path).query).get("theme", ["dark"])[0]
            svg = render_heatmap_svg(fetch_heatmap(), theme=theme).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "image/svg+xml; charset=utf-8")
            self.send_header("Cache-Control", "public, max-age=60, s-maxage=60, stale-while-revalidate=300")
            self.send_header("Content-Length", str(len(svg)))
            self.end_headers()
            self.wfile.write(svg)
        except Exception as err:
            body = f"heatmap error: {err}".encode("utf-8")
            self.send_response(500)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
