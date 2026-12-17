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
  repositoriesContributedTo(contributionTypes:[COMMIT,PULL_REQUEST,ISSUE]){totalCount}
  contributionsCollection{contributionYears totalCommitContributions totalPullRequestReviewContributions}}}""", u=USER)

stars, names, cursor = 0, [], None
owned = owned_empty = others = 0
while True:
    page = gql("""query($u:String!,$c:String){user(login:$u){
      repositories(first:100,after:$c,ownerAffiliations:[OWNER,COLLABORATOR,ORGANIZATION_MEMBER],
                   affiliations:[OWNER,COLLABORATOR,ORGANIZATION_MEMBER]){
        pageInfo{hasNextPage endCursor} nodes{nameWithOwner stargazerCount isEmpty}}}}""",
        u=USER, c=cursor)["repositories"]
    for repo in page["nodes"]:
        mine = repo["nameWithOwner"].split("/")[0].lower() == USER.lower()
        owned += mine
        others += not mine
        owned_empty += mine and repo["isEmpty"]
        if mine:
            stars += repo["stargazerCount"]
        if not repo["isEmpty"]:
            names.append(repo["nameWithOwner"])
    if not page["pageInfo"]["hasNextPage"]:
        break
    cursor = page["pageInfo"]["endCursor"]

# GitHub's own language totals include committed libraries, so count the code ourselves
EXT = {("Python", "#3572A5"): ".py", ("JavaScript", "#f1e05a"): ".js .jsx .mjs .cjs",
       ("TypeScript", "#3178c6"): ".ts .tsx", ("Dart", "#00B4AB"): ".dart", ("Java", "#b07219"): ".java",
       ("PHP", "#4F5D95"): ".php", ("Jupyter Notebook", "#DA5B0B"): ".ipynb", ("HTML", "#e34c26"): ".html",
       ("CSS", "#663399"): ".css .scss", ("C++", "#f34b7d"): ".cpp .hpp", ("C", "#555555"): ".c"}
BY_EXT = {e: lang for lang, exts in EXT.items() for e in exts.split()}
SKIP = {".git", "node_modules", "vendor", "site-packages", "venv", ".venv", "env", "dist", "build",
        ".next", "__pycache__", "Lib", "lib64"}

def notebook_code(file):
    """Code cells only: saved outputs and images would otherwise dominate."""
    try:
        with open(file, encoding="utf-8") as fh:
            cells = json.load(fh).get("cells", [])
        return sum(len("".join(c.get("source", ""))) for c in cells if c.get("cell_type") == "code")
    except (ValueError, OSError, AttributeError):
        return 0

def count(path, langs):
    for folder, dirs, files in os.walk(path):
        # "lib" is real source code in Flutter apps, so only the capitalised venv folder is skipped
        dirs[:] = [d for d in dirs if d not in SKIP and not os.path.exists(os.path.join(folder, d, "pyvenv.cfg"))]
        for f in files:
            lang = BY_EXT.get(os.path.splitext(f)[1].lower())
            file = os.path.join(folder, f)
            if lang and not f.endswith((".min.js", ".min.css")) and not os.path.islink(file):
                size = notebook_code(file) if f.endswith(".ipynb") else os.path.getsize(file)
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
print(f"Your own repositories: {owned} (empty: {owned_empty})")
print(f"Organization and collaborator repositories: {others}")
print(f"Analysed {analysed} of {len(names)} non-empty repositories, failed to clone: {len(names) - analysed}")
if not analysed:
    sys.exit("No repository could be cloned; check the token scopes")

days = {}
for year in user["contributionsCollection"]["contributionYears"]:
    cal = gql("""query($u:String!,$f:DateTime!,$t:DateTime!){user(login:$u){
      contributionsCollection(from:$f,to:$t){contributionCalendar{
        weeks{contributionDays{date contributionCount}}}}}}""",
        u=USER, f=f"{year}-01-01T00:00:00Z", t=f"{year}-12-31T23:59:59Z")
    for week in cal["contributionsCollection"]["contributionCalendar"]["weeks"]:
        for d in week["contributionDays"]:
            days[d["date"]] = d["contributionCount"]

today = dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30))).date()
total = run = longest = 0
first = start = best = None
for date in sorted(days):
    day = dt.date.fromisoformat(date)
    if day > today:
        break
    if days[date]:
        first = first or day
        total += days[date]
        start = start if run else day
        run += 1
        if run > longest:
            longest, best = run, (start, day)
    elif day != today:  # today can still get a commit
        run = 0

def span(a, b):
    return f"{a:%b} {a.day}, {a.year} - {b:%b} {b.day}, {b.year}" if a.year != b.year or b.year != today.year else f"{a:%b} {a.day} - {b:%b} {b.day}"

cc = user["contributionsCollection"]
commits, prs, issues = cc["totalCommitContributions"], user["pullRequests"]["totalCount"], user["issues"]["totalCount"]

# same weighting as the open source github-readme-stats rank
exp = lambda x: 1 - 2 ** -x
log = lambda x: x / (1 + x)
score = (2 * exp(commits / 250) + 3 * exp(prs / 50) + exp(issues / 25)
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

out = card(16, 16, 516, 214) + '<text x="38" y="52" class="h">Pasindu Widushan\'s GitHub stats</text>'
star = "M8 1l2 4.5 5 .5-3.7 3.3 1 4.9L8 11.7 3.7 14.2l1-4.9L1 6l5-.5z"
clock = "M8 1.5a6.5 6.5 0 1 0 .1 0M8 4.5V8l2.5 1.5"
pr = "M4 5v6M4 2a1.5 1.5 0 1 0 .1 0M4 11a1.5 1.5 0 1 0 .1 0M12 11a1.5 1.5 0 1 0 .1 0M12 11V6L9 3.5"
issue = "M8 1.5a6.5 6.5 0 1 0 .1 0M8 4.5v4M8 11v.5"
repo = "M3 13V2.5h10V14H5a2 2 0 0 1 0-3h8"
rows = [(star, "Total stars", stars), (clock, "Commits (12 months)", commits), (pr, "Total PRs", prs),
        (issue, "Total issues", issues), (repo, "Contributed to", user["repositoriesContributedTo"]["totalCount"])]
for i, (icon, label, value) in enumerate(rows):
    y = 86 + i * 30
    out += f'<path d="{icon}" class="i" transform="translate(38 {y-13})"/><text x="64" y="{y}">{label}:</text><text x="300" y="{y}" class="v">{value:,}</text>'
out += ring(440, 136, 46, max(.05, score)) + f'<text x="440" y="146" class="g">{grade}</text>'

out += card(548, 16, 316, 214) + '<text x="570" y="52" class="h">Most used languages</text>'
out += f'<text x="846" y="222" class="d" style="text-anchor:end">from {analysed} repos</text>'
all_bytes = sum(langs.values()) or 1
for i, ((name, color), size) in enumerate(sorted(langs.items(), key=lambda kv: -kv[1])[:4]):
    y, pct = 80 + i * 38, size * 100 / all_bytes
    out += (f'<text x="570" y="{y}">{escape(name)}</text><rect x="570" y="{y+8}" width="214" height="8" rx="4" fill="#d6ffe0" opacity=".18"/>'
            f'<rect x="570" y="{y+8}" width="{max(8, pct*2.14):.0f}" height="8" rx="4" fill="{color}"/>'
            f'<text x="794" y="{y+16}" class="s">{pct:.1f}%</text>')

out += card(150, 246, 580, 188)
out += '<path d="M343 268V412M537 268V412" stroke="#2f6b42"/>'
sides = [(246, total, "Total contributions", span(first, today) if first else "-"),
         (634, longest, "Longest streak", span(*best) if best else "-")]
for x, value, label, dates in sides:
    out += (f'<text x="{x}" y="326" class="big">{value:,}</text><text x="{x}" y="356" class="c">{label}</text>'
            f'<text x="{x}" y="380" class="d">{dates}</text>')
out += (ring(440, 318, 40, 1) + '<rect x="428" y="266" width="24" height="24" fill="#0a140e"/>'
        '<path d="M440 264c2 7 10 10 10 18a10 10 0 0 1-20 0c0-5 3-8 5-10 0 4 2 6 4 6 2-4-1-8 1-14z" fill="#b7ff3c"/>'
        f'<text x="440" y="329" class="big">{run:,}</text><text x="440" y="386" class="c v2">Current streak</text>'
        f'<text x="440" y="408" class="d">{span(start, start + dt.timedelta(run - 1)) if run else "-"}</text>')

open("assets/stats.svg", "w").write(f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 880 450" width="880">
<style>text{{font-family:ui-monospace,Menlo,Consolas,monospace;fill:#d6ffe0;font-size:13px}}
.h{{fill:#4dff7c;font-size:17px;font-weight:700}}.i{{fill:none;stroke:#b7ff3c;stroke-width:1.5}}.v{{text-anchor:end;fill:#b7ff3c;font-weight:700}}
.g{{font-size:28px;font-weight:800;text-anchor:middle}}.s{{font-size:11px;fill:#b7ff3c}}
.big{{font-size:30px;font-weight:800;text-anchor:middle;fill:#eafff0}}.c{{text-anchor:middle;fill:#4dff7c}}
.v2{{fill:#b7ff3c;font-weight:700}}.d{{text-anchor:middle;font-size:11px;fill:#7fbf8f}}</style>
<rect width="880" height="450" rx="10" fill="#070d09" stroke="#1d3a27"/>{out}</svg>''')
