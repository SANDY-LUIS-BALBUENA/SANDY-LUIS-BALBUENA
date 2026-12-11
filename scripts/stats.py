"""Builds assets/stats.svg (animated GitHub stats + top languages) from the GitHub GraphQL API.

Usage: GITHUB_TOKEN=... python3 scripts/stats.py <username> [output path]
"""
import json
import os
import sys
import urllib.request

USER = sys.argv[1]
OUT = sys.argv[2] if len(sys.argv) > 2 else "assets/stats.svg"
TOKEN = os.environ["GITHUB_TOKEN"]
# Private repos only add language percentages and counts; repo names are never shown.
PRIVACY = None if os.environ.get("STATS_INCLUDE_PRIVATE") == "1" else "PUBLIC"

QUERY = """
query($login: String!, $cursor: String, $privacy: RepositoryPrivacy) {
  user(login: $login) {
    followers { totalCount }
    pullRequests { totalCount }
    issues { totalCount }
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
      contributionCalendar { totalContributions }
    }
    repositories(first: 100, after: $cursor, ownerAffiliations: OWNER, isFork: false, privacy: $privacy) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes {
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
  }
}
"""


def gql(variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req) as r:
        data = json.load(r)
    if "errors" in data:
        raise SystemExit(data["errors"])
    return data["data"]["user"]


stars, langs, cursor, user = 0, {}, None, None
while True:
    page = gql({"login": USER, "cursor": cursor, "privacy": PRIVACY})
    user = user or page
    repos = page["repositories"]
    for repo in repos["nodes"]:
        stars += repo["stargazerCount"]
        for e in repo["languages"]["edges"]:
            name = e["node"]["name"]
            size, color = langs.get(name, (0, e["node"]["color"] or "#8b95b5"))
            langs[name] = (size + e["size"], color)
    if not repos["pageInfo"]["hasNextPage"]:
        break
    cursor = repos["pageInfo"]["endCursor"]

cc = user["contributionsCollection"]
stats = [
    ("Contributions (last year)", cc["contributionCalendar"]["totalContributions"], "#34d399"),
    ("Commits (last year)", cc["totalCommitContributions"] + cc["restrictedContributionsCount"], "#FF2D20"),
    ("Pull requests", user["pullRequests"]["totalCount"], "#a78bfa"),
    ("Issues", user["issues"]["totalCount"], "#FF3E00"),
    ("Public repos" if PRIVACY else "Repositories", user["repositories"]["totalCount"], "#61DAFB"),
    ("Stars earned", stars, "#facc15"),
]

total = sum(s for s, _ in langs.values()) or 1
top = sorted(langs.items(), key=lambda kv: -kv[1][0])[:6]

MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
W, H = 900, 280


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


rows = []
for i, (label, value, color) in enumerate(stats):
    y = 92 + i * 32
    d = 0.3 + i * 0.12
    rows.append(
        f'<g class="in" style="animation-delay:{d:.2f}s">'
        f'<circle cx="44" cy="{y-5}" r="5" fill="{color}"/>'
        f'<text x="60" y="{y}" class="l">{esc(label)}</text>'
        f'<text x="400" y="{y}" class="v" text-anchor="end">{value:,}</text></g>'
    )

# stacked language bar + legend
bar_x, bar_w, bar_y = 470, 400, 84
segs, legend, x = [], [], bar_x
for i, (name, (size, color)) in enumerate(top):
    w = bar_w * size / total
    segs.append(
        f'<rect x="{x:.1f}" y="{bar_y}" width="0" height="12" fill="{color}">'
        f'<animate attributeName="width" from="0" to="{w:.1f}" begin="{0.4 + i*0.15:.2f}s" dur=".6s" fill="freeze"/></rect>'
    )
    x += w
    col, row = i % 2, i // 2
    lx, ly = bar_x + col * 200, 136 + row * 34
    legend.append(
        f'<g class="in" style="animation-delay:{0.6 + i*0.12:.2f}s">'
        f'<circle cx="{lx+6}" cy="{ly-5}" r="6" fill="{color}"/>'
        f'<text x="{lx+20}" y="{ly}" class="l">{esc(name)}</text>'
        f'<text x="{lx+186}" y="{ly}" class="p" text-anchor="end">{size/total*100:.1f}%</text></g>'
    )

svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="GitHub stats and top languages for {esc(USER)}">
  <style>
    .h {{ font-family: {SANS}; font-size: 17px; font-weight: 800; fill: #e6edf3; }}
    .l {{ font-family: {SANS}; font-size: 14px; fill: #c9d1d9; }}
    .v {{ font-family: {MONO}; font-size: 15px; font-weight: 700; fill: #e6edf3; }}
    .p {{ font-family: {MONO}; font-size: 13px; fill: #8b95b5; }}
    .in {{ opacity: 0; animation: in .6s ease-out forwards; }}
    @keyframes in {{ from {{ opacity: 0; transform: translateX(-8px) }} to {{ opacity: 1; transform: none }} }}
  </style>
  <defs><clipPath id="bar"><rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="12" rx="6"/></clipPath></defs>
  <rect width="{W}" height="{H}" rx="18" fill="#0b1020"/>
  <line x1="440" y1="40" x2="440" y2="{H-30}" stroke="#30363d"/>
  <text x="36" y="52" class="h">⚡ GitHub stats</text>
  <text x="{bar_x}" y="52" class="h">🧬 Top languages</text>
  {''.join(rows)}
  <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="12" rx="6" fill="#161b22"/>
  <g clip-path="url(#bar)">{''.join(segs)}</g>
  {''.join(legend)}
</svg>
"""

os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
with open(OUT, "w") as f:
    f.write(svg)
print(f"wrote {OUT}: {len(top)} languages, {stars} stars")
