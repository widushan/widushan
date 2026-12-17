"""Builds assets/heatmap.svg from the public GitHub contribution calendar."""
import json, os, sys, urllib.request

USER = "widushan"
token = os.environ.get("GH_PAT")
if not token:
    sys.exit("GH_PAT secret is missing")
query = """query($u: String!) { user(login: $u) { contributionsCollection {
  contributionCalendar { totalContributions
    weeks { contributionDays { date contributionLevel } } } } } }"""
req = urllib.request.Request("https://api.github.com/graphql",
    data=json.dumps({"query": query, "variables": {"u": USER}}).encode(),
    headers={"Authorization": f"bearer {token}", "User-Agent": "readme"})
res = json.load(urllib.request.urlopen(req, timeout=30))
if "errors" in res:
    sys.exit(f"GitHub API error: {res['errors']}")
cal = res["data"]["user"]["contributionsCollection"]["contributionCalendar"]
LEVELS = ["NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE"]
days = [(d["date"], LEVELS.index(d["contributionLevel"]))
        for w in cal["weeks"] for d in w["contributionDays"]]
total = f'{cal["totalContributions"]:,}'

import datetime as dt
first = dt.date.fromisoformat(days[0][0])
first -= dt.timedelta(days=(first.weekday() + 1) % 7)  # back to Sunday
colors = ["#122117", "#0e5a2a", "#168a3c", "#25c253", "#4dff7c"]
cells, months, last = [], [], None
for date, level in days:
    d = dt.date.fromisoformat(date)
    week, row = divmod((d - first).days, 7)
    x, y = 34 + week * 15.6, 66 + row * 15.6
    cells.append(f'<rect class="c" x="{x:.1f}" y="{y:.1f}" width="12.5" height="12.5" rx="2" '
                 f'fill="{colors[int(level)]}" style="animation-delay:{week*.035+row*.02:.2f}s"/>')
    if row == 0 and d.month != last:
        if not months or x - months[-1][0] > 40:
            months.append((x, d.strftime("%b")))
        last = d.month

labels = "".join(f'<text x="{x:.1f}" y="56" class="s">{m}</text>' for x, m in months)
open("assets/heatmap.svg", "w").write(f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 880 212" width="880">
<style>text{{font-family:ui-monospace,Menlo,Consolas,monospace;fill:#d6ffe0}}.s{{font-size:11px;fill:#7fbf8f}}
.c{{opacity:0;animation:on .4s forwards}}@keyframes on{{to{{opacity:1}}}}
@media (prefers-reduced-motion:reduce){{.c{{opacity:1;animation:none}}}}</style>
<rect width="880" height="212" rx="10" fill="#070d09" stroke="#1d3a27"/>
<text x="24" y="31" font-size="16" font-weight="700">{total} contributions in the last year</text>
{labels}{"".join(cells)}
<text x="24" y="196" class="s">&gt; github activity bootup // contribution stream online</text></svg>''')
