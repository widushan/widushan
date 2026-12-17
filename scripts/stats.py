"""Scans original repositories for accurate language totals and writes assets/languages.json + fallback assets/stats.svg."""
import base64
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "api"))
from _github import fetch_profile_stats, get_token, render_stats_svg

TOKEN = get_token()
stats = fetch_profile_stats(TOKEN)
names = stats["original_repos"]

# Count programming languages only (HTML/CSS/Blade templates excluded so core languages like Dart show in Top 5)
EXT = {
    ("Python", "#3572A5"): ".py",
    ("JavaScript", "#f1e05a"): ".js .jsx .mjs .cjs",
    ("TypeScript", "#3178c6"): ".ts .tsx",
    ("Dart", "#00B4AB"): ".dart",
    ("Java", "#b07219"): ".java",
    ("PHP", "#4F5D95"): ".php",
    ("C#", "#178600"): ".cs",
    ("Jupyter Notebook", "#DA5B0B"): ".ipynb",
    ("C++", "#f34b7d"): ".cpp .hpp",
    ("C", "#555555"): ".c",
}
BY_EXT = {e: lang for lang, exts in EXT.items() for e in exts.split()}
SKIP = {
    ".git", "node_modules", "vendor", "bower_components", "site-packages", "venv", ".venv", "env",
    "dist", "build", ".next", ".nuxt", ".svelte-kit", "out", "coverage", "target", "__pycache__",
    "Lib", "lib64", ".dart_tool", ".gradle", "Pods", "wp-includes", "wp-admin",
}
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
    """Skip large single-line minified/bundled JS files not named .min.*."""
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
        dirs[:] = [
            d
            for d in dirs
            if d not in skip_here and not os.path.exists(os.path.join(folder, d, "pyvenv.cfg"))
        ]
        for f in files:
            low = f.lower()
            if low.endswith((".min.js", ".bundle.js", ".chunk.js", ".d.ts", ".blade.php")):
                continue
            lang = BY_EXT.get(os.path.splitext(low)[1])
            file = os.path.join(folder, f)
            if lang and not os.path.islink(file):
                size = notebook_code(file) if low.endswith(".ipynb") else os.path.getsize(file)
                if low.endswith((".js", ".jsx", ".mjs", ".cjs")) and is_minified_bundle(file, size):
                    continue
                langs[lang] = langs.get(lang, 0) + size


# the token goes through the environment so it never shows in a command line
git_env = dict(
    os.environ,
    GIT_CONFIG_COUNT="1",
    GIT_CONFIG_KEY_0="http.https://github.com/.extraheader",
    GIT_CONFIG_VALUE_0="AUTHORIZATION: basic "
    + base64.b64encode(f"x-access-token:{TOKEN}".encode()).decode(),
)
langs, analysed = {}, 0
for name in names:
    with tempfile.TemporaryDirectory() as tmp:
        # output is captured: Action logs of a public repo must not reveal private repo names
        done = subprocess.run(
            ["git", "clone", "-q", "--depth", "1", f"https://github.com/{name}.git", tmp],
            env=git_env,
            capture_output=True,
        )
        if done.returncode == 0:
            count(tmp, langs)
            analysed += 1

# counts only, never names: this log is public
print(f"Your own repositories: {stats['owned']} (forks: {stats['owned_forks']}, empty: {stats['owned_empty']})")
print(f"Analysed {analysed} of {len(names)} non-empty original repositories, failed to clone: {len(names) - analysed}")
if not analysed:
    sys.exit("No repository could be cloned; check the token scopes")

# Persist clean language breakdown for the live Vercel API endpoint
lang_payload = {
    "analysed": analysed,
    "languages": [
        {"name": name, "color": color, "bytes": size}
        for (name, color), size in sorted(langs.items(), key=lambda kv: -kv[1])
    ],
}
with open(os.path.join(ROOT, "assets", "languages.json"), "w", encoding="utf-8") as fh:
    json.dump(lang_payload, fh, indent=2)
    fh.write("\n")

svg = render_stats_svg(stats, langs, analysed)
with open(os.path.join(ROOT, "assets", "stats.svg"), "w", encoding="utf-8") as fh:
    fh.write(svg)
