"""Builds assets/stats.svg from the GitHub GraphQL API."""
import base64, datetime as dt, json, os, subprocess, sys, tempfile, urllib.request
from html import escape

USER = "widushan"
TOKEN = os.environ.get("GH_PAT") or sys.exit("GH_PAT secret is missing")

def gql(query, **variables):
    req = urllib.request.Request("https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {TOKEN}", "User-Agent": "readme"})
    res = json.load(urllib.request.urlopen(req, timeout=60))
    if "errors" in res:
        sys.exit(f"GitHub API error: {res['errors']}")
    return res["data"]["user"]

user = gql("""query($u:String!){user(login:$u){
  pullRequests{totalCount} issues{totalCount} followers{totalCount}
  contributionsCollection{contributionYears totalPullRequestReviewContributions}}}""", u=USER)

stars, names, cursor = 0, [], None
owned = owned_empty = owned_forks = 0
while True:
    page = gql("""query($u:String!,$c:String){user(login:$u){
      repositories(first:100,after:$c,ownerAffiliations:OWNER){
        pageInfo{hasNextPage endCursor} nodes{nameWithOwner stargazerCount isEmpty isFork}}}}""",
        u=USER, c=cursor)["repositories"]
    for repo in page["nodes"]:
        owned += 1
        owned_empty += repo["isEmpty"]
        owned_forks += repo["isFork"]
        if not repo["isFork"]:
            stars += repo["stargazerCount"]
            if not repo["isEmpty"]:
                names.append(repo["nameWithOwner"])
    if not page["pageInfo"]["hasNextPage"]:
        break
    cursor = page["pageInfo"]["endCursor"]

# GitHub's own language totals include committed libraries (e.g. venv), so count source files ourselves
EXT = {("Python", "#3572A5"): ".py", ("JavaScript", "#f1e05a"): ".js .jsx .mjs .cjs",
       ("TypeScript", "#3178c6"): ".ts .tsx", ("Dart", "#00B4AB"): ".dart", ("Java", "#b07219"): ".java",
       ("PHP", "#4F5D95"): ".php", ("Blade", "#f7523f"): ".blade.php", ("C#", "#178600"): ".cs",
       ("Jupyter Notebook", "#DA5B0B"): ".ipynb", ("HTML", "#e34c26"): ".html",
       ("CSS", "#663399"): ".css .scss", ("C++", "#f34b7d"): ".cpp .hpp", ("C", "#555555"): ".c"}
BY_EXT = {e: lang for lang, exts in EXT.items() for e in exts.split() if e != ".blade.php"}
BLADE = ("Blade", "#f7523f")
SKIP = {".git", "node_modules", "vendor", "bower_components", "site-packages", "venv", ".venv", "env",
        "dist", "build", ".next", ".nuxt", ".svelte-kit", "out", "coverage", "target", "__pycache__",
        "Lib", "lib64", ".dart_tool", ".gradle", "Pods", "wp-includes", "wp-admin"}
FLUTTER_PLATFORM_DIRS = {"linux", "windows", "macos", "ios", "android", "web"}
LARAVEL_SKIP_DIRS = {"storage", "public", "bootstrap"}

def notebook_code(file):
    """Code cells only: saved outputs and images would otherwise dominate."""
    try:
        with open(file, encoding="utf-8") as fh:
            cells = json.load(fh).get("cells", [])
        return sum(len("".join(c.get("source", ""))) for c in cells if c.get("cell_type") == "code")
    except (ValueError, OSError, AttributeError):
        return 0

def is_minified_bundle(file, size):
    """Skip large single-line minified/bundled JS or CSS files not named .min.*."""
    if size < 100_000:
        return False
    try:
        with open(file, "rb") as fh:
            sample = fh.read(16_384)
        lines = sample.count(b"\n") + 1
        return (len(sample) / lines) > 500
    except OSError:
        return False

def count(path, langs):
    is_flutter = os.path.exists(os.path.join(path, "pubspec.yaml"))
    is_laravel = os.path.exists(os.path.join(path, "artisan"))
    for folder, dirs, files in os.walk(path):
        at_root = folder == path
        skip_here = set(SKIP)
        if at_root and is_flutter:
            skip_here |= FLUTTER_PLATFORM_DIRS
        if at_root and is_laravel:
            skip_here |= LARAVEL_SKIP_DIRS
        # "lib" is real source code in Flutter apps, so only the capitalised venv folder is skipped
        dirs[:] = [d for d in dirs if d not in skip_here and not os.path.exists(os.path.join(folder, d, "pyvenv.cfg"))]
        for f in files:
            low = f.lower()
            if low.endswith((".min.js", ".min.css", ".bundle.js", ".chunk.js", ".d.ts")):
                continue
            lang = BLADE if low.endswith(".blade.php") else BY_EXT.get(os.path.splitext(low)[1])
            file = os.path.join(folder, f)
            if lang and not os.path.islink(file):
                size = notebook_code(file) if low.endswith(".ipynb") else os.path.getsize(file)
                if low.endswith((".js", ".css")) and is_minified_bundle(file, size):
                    continue
                langs[lang] = langs.get(lang, 0) + size

# the token goes through the environment so it never shows in a command line
git_env = dict(os.environ, GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="http.https://github.com/.extraheader",
               GIT_CONFIG_VALUE_0="AUTHORIZATION: basic " + base64.b64encode(f"x-access-token:{TOKEN}".encode()).decode())
langs, analysed = {}, 0
for name in names:
    with tempfile.TemporaryDirectory() as tmp:
        # output is captured: Action logs of a public repo must not reveal private repo names
        done = subprocess.run(["git", "clone", "-q", "--depth", "1", f"https://github.com/{name}.git", tmp],
                              env=git_env, capture_output=True)
        if done.returncode == 0:
            count(tmp, langs)
            analysed += 1
# counts only, never names: this log is public
print(f"Your own repositories: {owned} (forks: {owned_forks}, empty: {owned_empty})")
print(f"Analysed {analysed} of {len(names)} non-empty original repositories, failed to clone: {len(names) - analysed}")
if not analysed:
    sys.exit("No repository could be cloned; check the token scopes")

days = {}
all_commits = 0
for year in sorted(user["contributionsCollection"]["contributionYears"]):
    cal = gql("""query($u:String!,$f:DateTime!,$t:DateTime!){user(login:$u){
      contributionsCollection(from:$f,to:$t){
        totalCommitContributions
        contributionCalendar{weeks{contributionDays{date contributionCount}}}}}}""",
        u=USER, f=f"{year}-01-01T00:00:00Z", t=f"{year}-12-31T23:59:59Z")
    col = cal["contributionsCollection"]
    all_commits += col["totalCommitContributions"]
    for week in col["contributionCalendar"]["weeks"]:
        for d in week["contributionDays"]:
            if d["date"].startswith(f"{year}-"):
                days[d["date"]] = d["contributionCount"]

today = dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30))).date()
total = run = longest = 0
first = start = best = prev = None
for date in sorted(days):
    day = dt.date.fromisoformat(date)
    if day > today:
        break
    if prev and (day - prev).days > 1:
        run = 0
    if days[date]:
        first = first or day
        total += days[date]
        start = start if run else day
        run += 1
        if run > longest:
            longest, best = run, (start, day)
    elif day != today:  # today can still get a commit
        run = 0
    prev = day

def span(a, b):
    return f"{a:%b} {a.day}, {a.year} - {b:%b} {b.day}, {b.year}" if a.year != b.year or b.year != today.year else f"{a:%b} {a.day} - {b:%b} {b.day}"

cc = user["contributionsCollection"]
commits, prs, issues = all_commits, user["pullRequests"]["totalCount"], user["issues"]["totalCount"]

# same weighting as the open source github-readme-stats rank (all-commits median = 500)
exp = lambda x: 1 - 2 ** -x
log = lambda x: x / (1 + x)
score = (2 * exp(commits / 500) + 3 * exp(prs / 50) + exp(issues / 25)
         + exp(cc["totalPullRequestReviewContributions"] / 2)
         + 4 * log(stars / 50) + log(user["followers"]["totalCount"] / 10)) / 12
percentile = (1 - score) * 100
grade = next((g for limit, g in zip([1, 12.5, 25, 37.5, 50, 62.5, 75, 87.5],
              ["S", "A+", "A", "A-", "B+", "B", "B-", "C+"]) if percentile <= limit), "C")

def card(x, y, w, h):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="#0a140e" stroke="#2f6b42"/>'

def ring(cx, cy, r, fraction):
    c = 6.2832 * r
    return (f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#163322" stroke-width="7"/>'
            f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#4dff7c" stroke-width="7" stroke-linecap="round" '
            f'stroke-dasharray="{c*fraction:.1f} {c:.1f}" transform="rotate(-90 {cx} {cy})">'
            f'<animate attributeName="stroke-dasharray" from="0 {c:.1f}" to="{c*fraction:.1f} {c:.1f}" dur="1.4s"/></circle>')

out = card(16, 16, 516, 224) + '<text x="38" y="48" class="h">Pasindu Widushan\'s GitHub stats</text>'
star = "M8 1l2 4.5 5 .5-3.7 3.3 1 4.9L8 11.7 3.7 14.2l1-4.9L1 6l5-.5z"
clock = "M8 1.5a6.5 6.5 0 1 0 .1 0M8 4.5V8l2.5 1.5"
pr = "M4 5v6M4 2a1.5 1.5 0 1 0 .1 0M4 11a1.5 1.5 0 1 0 .1 0M12 11a1.5 1.5 0 1 0 .1 0M12 11V6L9 3.5"
issue = "M8 1.5a6.5 6.5 0 1 0 .1 0M8 4.5v4M8 11v.5"
repo = "M3 13V2.5h10V14H5a2 2 0 0 1 0-3h8"
rows = [(star, "Total stars", stars), (clock, "Total commits", commits), (pr, "Total PRs", prs),
        (issue, "Total issues", issues), (repo, "Repositories", owned)]
for i, (icon, label, value) in enumerate(rows):
    y = 84 + i * 31
    out += f'<path d="{icon}" class="i" transform="translate(38 {y-13})"/><text x="64" y="{y}">{label}:</text><text x="300" y="{y}" class="v">{value:,}</text>'
out += ring(440, 140, 46, max(.05, score)) + f'<text x="440" y="150" class="g">{grade}</text>'

out += card(548, 16, 316, 224) + '<text x="570" y="48" class="h">Most used languages</text>'
out += f'<text x="846" y="47" class="d" style="text-anchor:end">{analysed} repos</text>'
all_bytes = sum(langs.values()) or 1
for i, ((name, color), size) in enumerate(sorted(langs.items(), key=lambda kv: -kv[1])[:5]):
    y, pct = 74 + i * 33, size * 100 / all_bytes
    out += (f'<text x="570" y="{y}">{escape(name)}</text><rect x="570" y="{y+6}" width="214" height="7" rx="3.5" fill="#d6ffe0" opacity=".18"/>'
            f'<rect x="570" y="{y+6}" width="{max(8, pct*2.14):.0f}" height="7" rx="3.5" fill="{color}"/>'
            f'<text x="794" y="{y+13}" class="s">{pct:.1f}%</text>')

out += card(150, 256, 580, 188)
out += '<path d="M343 278V422M537 278V422" stroke="#2f6b42"/>'
sides = [(246, total, "Total contributions", span(first, today) if first else "-"),
         (634, longest, "Longest streak", span(*best) if best else "-")]
for x, value, label, dates in sides:
    out += (f'<text x="{x}" y="336" class="big">{value:,}</text><text x="{x}" y="366" class="c">{label}</text>'
            f'<text x="{x}" y="390" class="d">{dates}</text>')
out += (ring(440, 328, 40, 1) + '<rect x="428" y="276" width="24" height="24" fill="#0a140e"/>'
        '<path d="M440 274c2 7 10 10 10 18a10 10 0 0 1-20 0c0-5 3-8 5-10 0 4 2 6 4 6 2-4-1-8 1-14z" fill="#b7ff3c"/>'
        f'<text x="440" y="339" class="big">{run:,}</text><text x="440" y="396" class="c v2">Current streak</text>'
        f'<text x="440" y="418" class="d">{span(start, start + dt.timedelta(run - 1)) if run else "-"}</text>')

open("assets/stats.svg", "w").write(f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 880 460" width="880">
<style>text{{font-family:ui-monospace,Menlo,Consolas,monospace;fill:#d6ffe0;font-size:13px}}
.h{{fill:#4dff7c;font-size:17px;font-weight:700}}.i{{fill:none;stroke:#b7ff3c;stroke-width:1.5}}.v{{text-anchor:end;fill:#b7ff3c;font-weight:700}}
.g{{font-size:28px;font-weight:800;text-anchor:middle}}.s{{font-size:11px;fill:#b7ff3c}}
.big{{font-size:30px;font-weight:800;text-anchor:middle;fill:#eafff0}}.c{{text-anchor:middle;fill:#4dff7c}}
.v2{{fill:#b7ff3c;font-weight:700}}.d{{text-anchor:middle;font-size:11px;fill:#7fbf8f}}</style>
<rect width="880" height="460" rx="10" fill="#070d09" stroke="#1d3a27"/>{out}</svg>''')
