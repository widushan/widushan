"""Shared GitHub GraphQL queries and SVG renderers for live API and Actions."""
import base64
import datetime as dt
import json
import os
import urllib.request
from html import escape

USER = "widushan"
SLST = dt.timezone(dt.timedelta(hours=5, minutes=30))
LEVELS = ["NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE"]
HEATMAP_COLORS = {
    "dark": ["#122117", "#0e5a2a", "#168a3c", "#25c253", "#4dff7c"],
    "light": ["#e4efe7", "#9be9a8", "#40c463", "#30a14e", "#216e39"],
}

THEMES = {
    "dark": {
        "bg": "#070d09",
        "border": "#1d3a27",
        "card": "#0a140e",
        "card_border": "#2f6b42",
        "divider": "#1d3a27",
        "card_divider": "#2f6b42",
        "text": "#d6ffe0",
        "strong": "#eafff0",
        "accent": "#4dff7c",
        "accent2": "#b7ff3c",
        "dim": "#7fbf8f",
        "ring_bg": "#163322",
        "bar_bg": "#d6ffe0",
        "bar_bg_op": ".18",
        "chip_bg": "#0d1c13",
        "chip_border": "#b7ff3c",
        "chip_text": "#b7ff3c",
        "dots": ("#2f6b42", "#4dff7c", "#b7ff3c"),
        "glow1": "#4dff7c",
        "glow1_op": ".22",
        "glow2": "#168a3c",
        "glow2_op": ".07",
        "glow_end": "#0a140e",
    },
    "light": {
        "bg": "#f4faf6",
        "border": "#c5e2ce",
        "card": "#ffffff",
        "card_border": "#b8dcc3",
        "divider": "#d8ecde",
        "card_divider": "#c5e2ce",
        "text": "#163020",
        "strong": "#0b1f13",
        "accent": "#16a34a",
        "accent2": "#15803d",
        "dim": "#4d7059",
        "ring_bg": "#dcfce7",
        "bar_bg": "#dcfce7",
        "bar_bg_op": "1",
        "chip_bg": "#ecfdf3",
        "chip_border": "#22c55e",
        "chip_text": "#15803d",
        "dots": ("#bbf7d0", "#4ade80", "#16a34a"),
        "glow1": "#22c55e",
        "glow1_op": ".16",
        "glow2": "#86efac",
        "glow2_op": ".06",
        "glow_end": "#ffffff",
    },
}


def get_theme(name):
    return "light" if name == "light" else "dark"


def get_token():
    token = os.environ.get("GH_PAT")
    if not token:
        raise RuntimeError("GH_PAT environment variable is missing")
    return token


def gql(query, token=None, **variables):
    token = token or get_token()
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token}", "User-Agent": "widushan-profile"},
    )
    res = json.load(urllib.request.urlopen(req, timeout=30))
    if "errors" in res:
        raise RuntimeError(f"GitHub API error: {res['errors']}")
    return res["data"]


def fetch_heatmap(token=None):
    data = gql(
        """query {
          viewer {
            contributionsCollection {
              contributionCalendar {
                totalContributions
                weeks { contributionDays { date contributionLevel } }
              }
            }
          }
        }""",
        token=token,
    )
    return data["viewer"]["contributionsCollection"]["contributionCalendar"]


def render_heatmap_svg(cal, theme="dark"):
    tname = get_theme(theme)
    th = THEMES[tname]
    colors = HEATMAP_COLORS[tname]
    days = [
        (d["date"], LEVELS.index(d["contributionLevel"]))
        for w in cal["weeks"]
        for d in w["contributionDays"]
    ]
    total = f'{cal["totalContributions"]:,}'
    first = dt.date.fromisoformat(days[0][0])
    first -= dt.timedelta(days=(first.weekday() + 1) % 7)  # back to Sunday
    cells, months, last = [], [], None
    for date, level in days:
        d = dt.date.fromisoformat(date)
        week, row = divmod((d - first).days, 7)
        x, y = 34 + week * 15.6, 66 + row * 15.6
        cells.append(
            f'<rect class="c" x="{x:.1f}" y="{y:.1f}" width="12.5" height="12.5" rx="2" '
            f'fill="{colors[int(level)]}" style="animation-delay:{week*.035+row*.02:.2f}s"/>'
        )
        if row == 0 and d.month != last:
            if not months or x - months[-1][0] > 40:
                months.append((x, d.strftime("%b")))
            last = d.month
    labels = "".join(f'<text x="{x:.1f}" y="56" class="s">{m}</text>' for x, m in months)
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 880 212" width="880">\n'
        f"<style>text{{font-family:ui-monospace,Menlo,Consolas,monospace;fill:{th['text']}}}.s{{font-size:11px;fill:{th['dim']}}}\n"
        ".c{opacity:0;animation:on .4s forwards}@keyframes on{to{opacity:1}}\n"
        "@media (prefers-reduced-motion:reduce){.c{opacity:1;animation:none}}</style>\n"
        f'<rect width="880" height="212" rx="10" fill="{th["bg"]}" stroke="{th["border"]}"/>\n'
        f'<text x="24" y="31" font-size="16" font-weight="700" fill="{th["strong"]}">{total} contributions in the last year</text>\n'
        f'{labels}{"".join(cells)}\n'
        '<text x="24" y="196" class="s">&gt; github activity bootup // contribution stream online</text></svg>'
    )


def fetch_profile_stats(token=None):
    """Fetch live stars, repos, PRs, issues, followers, all-time commits, and streaks in 2 GraphQL calls."""
    token = token or get_token()
    data = gql(
        """query {
          viewer {
            pullRequests { totalCount }
            issues { totalCount }
            followers { totalCount }
            contributionsCollection {
              contributionYears
              totalPullRequestReviewContributions
            }
            repositories(first: 100, ownerAffiliations: OWNER) {
              pageInfo { hasNextPage endCursor }
              nodes { nameWithOwner stargazerCount isEmpty isFork }
            }
          }
        }""",
        token=token,
    )
    viewer = data["viewer"]
    repos = list(viewer["repositories"]["nodes"])
    page_info = viewer["repositories"]["pageInfo"]
    while page_info["hasNextPage"]:
        page = gql(
            """query($c: String) {
              viewer {
                repositories(first: 100, after: $c, ownerAffiliations: OWNER) {
                  pageInfo { hasNextPage endCursor }
                  nodes { nameWithOwner stargazerCount isEmpty isFork }
                }
              }
            }""",
            token=token,
            c=page_info["endCursor"],
        )["viewer"]["repositories"]
        repos.extend(page["nodes"])
        page_info = page["pageInfo"]

    stars = owned = owned_empty = owned_forks = 0
    original_repos = []
    for repo in repos:
        owned += 1
        owned_empty += bool(repo["isEmpty"])
        owned_forks += bool(repo["isFork"])
        if not repo["isFork"]:
            stars += repo["stargazerCount"]
            if not repo["isEmpty"]:
                original_repos.append(repo["nameWithOwner"])

    years = sorted(viewer["contributionsCollection"]["contributionYears"])
    days = {}
    all_commits = 0
    if years:
        aliases = "\n".join(
            f'y{y}: contributionsCollection(from: "{y}-01-01T00:00:00Z", to: "{y}-12-31T23:59:59Z") {{'
            f" totalCommitContributions"
            f" contributionCalendar {{ weeks {{ contributionDays {{ date contributionCount }} }} }} }}"
            for y in years
        )
        cal_data = gql(f"query {{ viewer {{ {aliases} }} }}", token=token)["viewer"]
        for y in years:
            col = cal_data[f"y{y}"]
            all_commits += col["totalCommitContributions"]
            prefix = f"{y}-"
            for week in col["contributionCalendar"]["weeks"]:
                for d in week["contributionDays"]:
                    if d["date"].startswith(prefix):
                        days[d["date"]] = d["contributionCount"]

    today = dt.datetime.now(SLST).date()
    total_contribs = run = longest = 0
    first = start = best = prev = None
    for date in sorted(days):
        day = dt.date.fromisoformat(date)
        if day > today:
            break
        if prev and (day - prev).days > 1:
            run = 0
        if days[date]:
            first = first or day
            total_contribs += days[date]
            start = start if run else day
            run += 1
            if run > longest:
                longest, best = run, (start, day)
        elif day != today:  # today can still get a commit
            run = 0
        prev = day

    return {
        "stars": stars,
        "commits": all_commits,
        "prs": viewer["pullRequests"]["totalCount"],
        "issues": viewer["issues"]["totalCount"],
        "followers": viewer["followers"]["totalCount"],
        "reviews": viewer["contributionsCollection"]["totalPullRequestReviewContributions"],
        "owned": owned,
        "owned_empty": owned_empty,
        "owned_forks": owned_forks,
        "original_repos": original_repos,
        "total_contributions": total_contribs,
        "first_day": first,
        "today": today,
        "current_streak": run,
        "current_start": start,
        "longest_streak": longest,
        "longest_span": best,
    }


def load_cached_languages():
    """Load pre-scanned language breakdown from assets/languages.json."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(root, "assets", "languages.json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        langs = {
            (item["name"], item["color"]): item["bytes"]
            for item in data.get("languages", [])
        }
        return langs, data.get("analysed", 0)
    return {}, 0


def render_stats_svg(stats, langs, analysed, theme="dark"):
    th = THEMES[get_theme(theme)]
    today = stats["today"]

    def span(a, b):
        if a.year != b.year or b.year != today.year:
            return f"{a:%b} {a.day}, {a.year} - {b:%b} {b.day}, {b.year}"
        return f"{a:%b} {a.day} - {b:%b} {b.day}"

    # same weighting as open source github-readme-stats rank (all-commits median = 500)
    exp = lambda x: 1 - 2 ** -x
    log = lambda x: x / (1 + x)
    score = (
        2 * exp(stats["commits"] / 500)
        + 3 * exp(stats["prs"] / 50)
        + exp(stats["issues"] / 25)
        + exp(stats["reviews"] / 2)
        + 4 * log(stats["stars"] / 50)
        + log(stats["followers"] / 10)
    ) / 12
    percentile = (1 - score) * 100
    grade = next(
        (
            g
            for limit, g in zip(
                [1, 12.5, 25, 37.5, 50, 62.5, 75, 87.5],
                ["S", "A+", "A", "A-", "B+", "B", "B-", "C+"],
            )
            if percentile <= limit
        ),
        "C",
    )

    def card(x, y, w, h):
        return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{th["card"]}" stroke="{th["card_border"]}"/>'

    def ring(cx, cy, r, fraction):
        c = 6.2832 * r
        return (
            f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{th["ring_bg"]}" stroke-width="7"/>'
            f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{th["accent"]}" stroke-width="7" stroke-linecap="round" '
            f'stroke-dasharray="{c*fraction:.1f} {c:.1f}" transform="rotate(-90 {cx} {cy})">'
            f'<animate attributeName="stroke-dasharray" from="0 {c:.1f}" to="{c*fraction:.1f} {c:.1f}" dur="1.4s"/></circle>'
        )

    out = card(16, 16, 516, 224) + '<text x="38" y="48" class="h">Pasindu Widushan\'s GitHub stats</text>'
    star = "M8 1l2 4.5 5 .5-3.7 3.3 1 4.9L8 11.7 3.7 14.2l1-4.9L1 6l5-.5z"
    clock = "M8 1.5a6.5 6.5 0 1 0 .1 0M8 4.5V8l2.5 1.5"
    pr = "M4 5v6M4 2a1.5 1.5 0 1 0 .1 0M4 11a1.5 1.5 0 1 0 .1 0M12 11a1.5 1.5 0 1 0 .1 0M12 11V6L9 3.5"
    issue = "M8 1.5a6.5 6.5 0 1 0 .1 0M8 4.5v4M8 11v.5"
    repo = "M3 13V2.5h10V14H5a2 2 0 0 1 0-3h8"
    rows = [
        (star, "Total stars", stats["stars"]),
        (clock, "Total commits", stats["commits"]),
        (pr, "Total PRs", stats["prs"]),
        (issue, "Total issues", stats["issues"]),
        (repo, "Repositories", stats["owned"]),
    ]
    for i, (icon, label, value) in enumerate(rows):
        y = 84 + i * 31
        out += (
            f'<path d="{icon}" class="i" transform="translate(38 {y-13})"/>'
            f'<text x="64" y="{y}">{label}:</text>'
            f'<text x="300" y="{y}" class="v">{value:,}</text>'
        )
    out += ring(440, 140, 46, max(0.05, score)) + f'<text x="440" y="150" class="g">{grade}</text>'

    out += card(548, 16, 316, 224) + '<text x="570" y="48" class="h">Most used languages</text>'
    if analysed:
        out += f'<text x="846" y="47" class="d" style="text-anchor:end">{analysed} repos</text>'
    all_bytes = sum(langs.values()) or 1
    for i, ((name, color), size) in enumerate(sorted(langs.items(), key=lambda kv: -kv[1])[:5]):
        y, pct = 74 + i * 33, size * 100 / all_bytes
        out += (
            f'<text x="570" y="{y}">{escape(name)}</text>'
            f'<rect x="570" y="{y+6}" width="214" height="7" rx="3.5" fill="{th["bar_bg"]}" opacity="{th["bar_bg_op"]}"/>'
            f'<rect x="570" y="{y+6}" width="{max(8, pct*2.14):.0f}" height="7" rx="3.5" fill="{color}"/>'
            f'<text x="794" y="{y+13}" class="s">{pct:.1f}%</text>'
        )

    out += card(150, 256, 580, 188)
    out += f'<path d="M343 278V422M537 278V422" stroke="{th["card_divider"]}"/>'
    first = stats["first_day"]
    best = stats["longest_span"]
    run = stats["current_streak"]
    start = stats["current_start"]
    sides = [
        (246, stats["total_contributions"], "Total contributions", span(first, today) if first else "-"),
        (634, stats["longest_streak"], "Longest streak", span(*best) if best else "-"),
    ]
    for x, value, label, dates in sides:
        out += (
            f'<text x="{x}" y="336" class="big">{value:,}</text>'
            f'<text x="{x}" y="366" class="c">{label}</text>'
            f'<text x="{x}" y="390" class="d">{dates}</text>'
        )
    out += (
        ring(440, 328, 40, 1)
        + f'<rect x="428" y="276" width="24" height="24" fill="{th["card"]}"/>'
        + f'<path d="M440 274c2 7 10 10 10 18a10 10 0 0 1-20 0c0-5 3-8 5-10 0 4 2 6 4 6 2-4-1-8 1-14z" fill="{th["accent2"]}"/>'
        + f'<text x="440" y="339" class="big">{run:,}</text>'
        + '<text x="440" y="396" class="c v2">Current streak</text>'
        + f'<text x="440" y="418" class="d">{span(start, start + dt.timedelta(run - 1)) if run else "-"}</text>'
    )

    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 880 460" width="880">\n'
        f"<style>text{{font-family:ui-monospace,Menlo,Consolas,monospace;fill:{th['text']};font-size:13px}}\n"
        f".h{{fill:{th['accent']};font-size:17px;font-weight:700}}.i{{fill:none;stroke:{th['accent2']};stroke-width:1.5}}.v{{text-anchor:end;fill:{th['accent2']};font-weight:700}}\n"
        f".g{{font-size:28px;font-weight:800;text-anchor:middle;fill:{th['strong']}}}.s{{font-size:11px;fill:{th['accent2']};font-weight:600}}\n"
        f".big{{font-size:30px;font-weight:800;text-anchor:middle;fill:{th['strong']}}}.c{{text-anchor:middle;fill:{th['accent']}}}\n"
        f".v2{{fill:{th['accent2']};font-weight:700}}.d{{text-anchor:middle;font-size:11px;fill:{th['dim']}}}</style>\n"
        f'<rect width="880" height="460" rx="10" fill="{th["bg"]}" stroke="{th["border"]}"/>{out}</svg>'
    )


def fetch_latest_project(token=None):
    """Fetch the most recently pushed public original repository (excluding the profile README repo)."""
    data = gql(
        """query {
          viewer {
            repositories(
              first: 10
              privacy: PUBLIC
              isFork: false
              ownerAffiliations: OWNER
              orderBy: { field: PUSHED_AT, direction: DESC }
            ) {
              nodes {
                name
                pushedAt
                primaryLanguage { name color }
              }
            }
          }
        }""",
        token=token,
    )
    nodes = data["viewer"]["repositories"]["nodes"]
    chosen = next((n for n in nodes if n["name"].lower() != USER.lower()), nodes[0] if nodes else None)
    if not chosen:
        return {"name": USER, "lang": "Python", "color": "#3572A5", "pushed_at": None}
    lang = chosen.get("primaryLanguage") or {}
    return {
        "name": chosen["name"],
        "lang": lang.get("name") or "Code",
        "color": lang.get("color") or "#4dff7c",
        "pushed_at": chosen.get("pushedAt"),
    }


def load_mascot_b64():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(root, "assets", "mascot.png")
    if os.path.exists(path):
        with open(path, "rb") as fh:
            return base64.b64encode(fh.read()).decode("ascii")
    return ""


def _time_ago(iso_ts, now_utc):
    if not iso_ts:
        return "recently"
    pushed = dt.datetime.fromisoformat(iso_ts.replace("Z", "+00:00"))
    secs = max(0, int((now_utc - pushed).total_seconds()))
    if secs < 60:
        return "just now"
    if secs < 3600:
        return f"{secs // 60}m ago"
    if secs < 86400:
        return f"{secs // 3600}h ago"
    days = secs // 86400
    if days < 30:
        return f"{days}d ago"
    return f"{days // 30}mo ago"


def render_footer_svg(project, mascot_b64, theme="dark"):
    th = THEMES[get_theme(theme)]
    d1, d2, d3 = th["dots"]
    now_utc = dt.datetime.now(dt.timezone.utc)
    now_sl = now_utc.astimezone(SLST)
    time_str = now_sl.strftime("%I:%M %p").lstrip("0") + " SLST"

    repo_name = project["name"]
    if len(repo_name) > 30:
        repo_name = repo_name[:29] + "…"
    lang = project["lang"]
    lang_color = project["color"]
    ago = _time_ago(project.get("pushed_at"), now_utc)

    mascot_tag = (
        f'<g class="bob"><image x="654" y="44" width="176" height="176" '
        f'href="data:image/png;base64,{mascot_b64}"/></g>'
        if mascot_b64
        else ""
    )

    chips = [
        (36, 98, "Internships"),
        (144, 84, "Freelance"),
        (238, 212, "AI/ML &amp; Full-Stack Collabs"),
    ]
    chips_svg = "".join(
        f'<rect x="{x}" y="135" width="{w}" height="24" rx="4" fill="{th["chip_bg"]}" stroke="{th["chip_border"]}" stroke-opacity=".8"/>'
        f'<text x="{x + w / 2:.1f}" y="151" class="chip">{label}</text>'
        for x, w, label in chips
    )

    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 880 248" width="880">\n'
        "<style>"
        f"text{{font-family:ui-monospace,Menlo,Consolas,monospace;fill:{th['text']};font-size:12.5px}}"
        f".cmd{{fill:{th['accent']};font-weight:700}}.val{{fill:{th['strong']};font-weight:700;font-size:13.5px}}"
        f".dim{{fill:{th['dim']};font-size:11.5px}}.lime{{fill:{th['accent2']};font-weight:700}}"
        f".chip{{fill:{th['chip_text']};font-size:11.5px;font-weight:600;text-anchor:middle}}"
        f".cur{{fill:{th['accent2']};font-weight:800;animation:blink 1s steps(1) infinite}}"
        ".pulse{animation:pulse 2.2s ease-in-out infinite}"
        ".bob{animation:bob 3.6s ease-in-out infinite}"
        "@keyframes blink{50%{opacity:0}}"
        "@keyframes pulse{0%,100%{opacity:1}50%{opacity:.35}}"
        "@keyframes bob{0%,100%{transform:translateY(0)}50%{transform:translateY(-4px)}}"
        "@media (prefers-reduced-motion:reduce){.cur,.pulse,.bob{animation:none}}"
        "</style>\n"
        "<defs>"
        '<radialGradient id="mg" cx="50%" cy="54%" r="48%">'
        f'<stop offset="0%" stop-color="{th["glow1"]}" stop-opacity="{th["glow1_op"]}"/>'
        f'<stop offset="65%" stop-color="{th["glow2"]}" stop-opacity="{th["glow2_op"]}"/>'
        f'<stop offset="100%" stop-color="{th["glow_end"]}" stop-opacity="0"/>'
        "</radialGradient>"
        "</defs>\n"
        f'<rect width="880" height="248" rx="10" fill="{th["bg"]}" stroke="{th["border"]}"/>\n'
        # Left terminal card
        f'<rect x="16" y="16" width="588" height="216" rx="6" fill="{th["card"]}" stroke="{th["card_border"]}"/>\n'
        f'<path d="M16 44H604" stroke="{th["divider"]}"/>\n'
        f'<circle cx="32" cy="30" r="4" fill="{d1}"/>'
        f'<circle cx="46" cy="30" r="4" fill="{d2}"/>'
        f'<circle cx="60" cy="30" r="4" fill="{d3}"/>\n'
        '<text x="76" y="34" class="dim">widushan@sltc:~ — bash</text>\n'
        f'<text x="588" y="34" class="dim" style="text-anchor:end"><tspan fill="{th["accent"]}" class="pulse">● </tspan>LIVE · {escape(time_str)}</text>\n'
        # Row 1: currently building
        '<text x="36" y="72"><tspan class="cmd">$ currently --building</tspan></text>\n'
        f'<text x="36" y="96"><tspan class="dim">→ </tspan><tspan class="val">{escape(repo_name)}</tspan>'
        f'<tspan class="dim">  ·  </tspan><tspan fill="{escape(lang_color)}" font-weight="700">●</tspan>'
        f'<tspan class="lime"> {escape(lang)}</tspan>'
        f'<tspan class="dim">  ·  {escape(ago)}</tspan></text>\n'
        # Row 2: open to chips
        '<text x="36" y="125"><tspan class="cmd">$ status --open-to</tspan></text>\n'
        f"{chips_svg}\n"
        # Row 3: ping contact
        '<text x="36" y="186"><tspan class="cmd">$ ping</tspan>'
        '<tspan class="dim"> → </tspan>'
        '<tspan>widushanp@gmail.com</tspan>'
        '<tspan class="dim">  ·  </tspan>'
        '<tspan>pasindu-widushan.vercel.app</tspan></text>\n'
        # Row 4: exit sign-off
        '<text x="36" y="214"><tspan class="cmd">$ exit 0</tspan>'
        '<tspan class="dim">  // thanks for visiting — feel free to drop a ★ </tspan>'
        '<tspan class="cur">_</tspan></text>\n'
        # Right mascot frame
        f'<rect x="620" y="16" width="244" height="216" rx="6" fill="{th["card"]}" stroke="{th["card_border"]}"/>\n'
        '<ellipse cx="742" cy="132" rx="96" ry="86" fill="url(#mg)"/>\n'
        '<text x="634" y="34" class="cmd" style="font-size:11px">mascot.exe</text>\n'
        f'<text x="850" y="34" class="dim" style="text-anchor:end;font-size:11px"><tspan fill="{th["accent"]}" class="pulse">● </tspan>coding</text>\n'
        f"{mascot_tag}\n"
        "</svg>"
    )

