"""Builds fallback assets/heatmap.svg from the GitHub GraphQL API."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "api"))
from _github import fetch_heatmap, render_heatmap_svg

svg = render_heatmap_svg(fetch_heatmap())
with open(os.path.join(ROOT, "assets", "heatmap.svg"), "w", encoding="utf-8") as fh:
    fh.write(svg)
