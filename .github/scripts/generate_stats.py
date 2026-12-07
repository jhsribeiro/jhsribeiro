import html
import json
import os
import urllib.request

USERNAME = os.environ.get("GITHUB_ACTOR", "jhsribeiro")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
OUT_DIR = "dist"


def graphql(query: str, variables: dict) -> dict:
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": "github-profile-stats-generator",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    if "errors" in payload:
        raise RuntimeError(payload["errors"])
    return payload["data"]


QUERY = """
query($login: String!) {
  user(login: $login) {
    followers { totalCount }
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
      restrictedContributionsCount
    }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
      nodes {
        stargazerCount
        forkCount
        languages(first: 8, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node { name color }
          }
        }
      }
    }
  }
}
"""


def fetch_stats() -> tuple[dict, list[tuple[str, int, str]]]:
    data = graphql(QUERY, {"login": USERNAME})["user"]
    contrib = data["contributionsCollection"]
    repos = data["repositories"]["nodes"]

    total_stars = sum(r["stargazerCount"] for r in repos)
    total_forks = sum(r["forkCount"] for r in repos)
    total_commits = (
        contrib["totalCommitContributions"] + contrib["restrictedContributionsCount"]
    )

    lang_totals: dict[str, list] = {}
    for repo in repos:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            color = edge["node"]["color"] or "#ff9b75"
            size = edge["size"]
            if name not in lang_totals:
                lang_totals[name] = [0, color]
            lang_totals[name][0] += size

    sorted_langs = sorted(
        ((name, val[0], val[1]) for name, val in lang_totals.items()),
        key=lambda x: x[1],
        reverse=True,
    )[:6]

    stats = {
        "repos": data["repositories"]["totalCount"],
        "stars": total_stars,
        "commits": total_commits,
        "prs": contrib["totalPullRequestContributions"],
        "issues": contrib["totalIssueContributions"],
        "forks": total_forks,
        "followers": data["followers"]["totalCount"],
    }
    return stats, sorted_langs


THEMES = {
    "dark": {
        "bg": "#191c19",
        "border": "#3c423b",
        "title": "#ff9b75",
        "text": "#f2f1e9",
        "muted": "#bec3b8",
        "accent": "#fca171",
        "track": "#222621",
    },
    "light": {
        "bg": "#f8f7f3",
        "border": "#dedfd7",
        "title": "#bd4926",
        "text": "#272923",
        "muted": "#63655e",
        "accent": "#d45a30",
        "track": "#eae9e2",
    },
}


def render_stats_svg(stats: dict, theme_name: str) -> str:
    t = THEMES[theme_name]
    rows = [
        ("Repositórios públicos", stats["repos"]),
        ("Commits (último ano)", stats["commits"]),
        ("Pull Requests", stats["prs"]),
        ("Estrelas recebidas", stats["stars"]),
        ("Seguidores", stats["followers"]),
    ]
    row_svg = []
    for idx, (label, val) in enumerate(rows):
        y = 68 + idx * 24
        row_svg.append(
            f'<text x="24" y="{y}" fill="{t["muted"]}" font-family="Segoe UI, -apple-system, sans-serif" font-size="13">{html.escape(label)}</text>'
            f'<text x="356" y="{y}" text-anchor="end" fill="{t["text"]}" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="13" font-weight="600">{val}</text>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 380 195" width="380" height="195" fill="none">
  <rect x="0.75" y="0.75" width="378.5" height="193.5" rx="10" fill="{t["bg"]}" stroke="{t["border"]}" stroke-width="1.5" />
  <circle cx="28" cy="30" r="4" fill="{t["title"]}" />
  <text x="40" y="34" fill="{t["title"]}" font-family="Segoe UI, -apple-system, sans-serif" font-size="15" font-weight="600">Estatísticas · {html.escape(USERNAME)}</text>
  <line x1="24" y1="46" x2="356" y2="46" stroke="{t["border"]}" stroke-width="1" />
  {"".join(row_svg)}
</svg>
"""


def render_langs_svg(langs: list[tuple[str, int, str]], theme_name: str) -> str:
    t = THEMES[theme_name]
    total = sum(size for _, size, _ in langs) or 1

    # Stacked progress bar
    bar_x = 24
    bar_w = 332
    bar_segments = []
    curr_x = float(bar_x)
    for _, size, color in langs:
        seg_w = (size / total) * bar_w
        bar_segments.append(
            f'<rect x="{curr_x:.2f}" y="58" width="{max(seg_w, 1.5):.2f}" height="9" fill="{color}" />'
        )
        curr_x += seg_w

    legend_items = []
    for idx, (name, size, color) in enumerate(langs):
        pct = (size / total) * 100
        col = idx % 2
        row = idx // 2
        x = 24 + col * 170
        y = 94 + row * 30
        legend_items.append(
            f'<circle cx="{x + 5}" cy="{y - 4}" r="4.5" fill="{color}" />'
            f'<text x="{x + 16}" y="{y}" fill="{t["text"]}" font-family="Segoe UI, -apple-system, sans-serif" font-size="12.5">{html.escape(name)}</text>'
            f'<text x="{x + 154}" y="{y}" text-anchor="end" fill="{t["muted"]}" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="11.5">{pct:.1f}%</text>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 380 195" width="380" height="195" fill="none">
  <defs>
    <clipPath id="barClip_{theme_name}">
      <rect x="24" y="58" width="332" height="9" rx="4.5" />
    </clipPath>
  </defs>
  <rect x="0.75" y="0.75" width="378.5" height="193.5" rx="10" fill="{t["bg"]}" stroke="{t["border"]}" stroke-width="1.5" />
  <circle cx="28" cy="30" r="4" fill="{t["title"]}" />
  <text x="40" y="34" fill="{t["title"]}" font-family="Segoe UI, -apple-system, sans-serif" font-size="15" font-weight="600">Linguagens Mais Usadas</text>
  <rect x="24" y="58" width="332" height="9" rx="4.5" fill="{t["track"]}" />
  <g clip-path="url(#barClip_{theme_name})">
    {"".join(bar_segments)}
  </g>
  {"".join(legend_items)}
</svg>
"""


def main() -> None:
    os.makedirs(OUT_DIR, exist_ok=True)
    stats, langs = fetch_stats()
    for theme in ("dark", "light"):
        with open(os.path.join(OUT_DIR, f"stats-{theme}.svg"), "w", encoding="utf-8") as f:
            f.write(render_stats_svg(stats, theme))
        with open(os.path.join(OUT_DIR, f"langs-{theme}.svg"), "w", encoding="utf-8") as f:
            f.write(render_langs_svg(langs, theme))


if __name__ == "__main__":
    main()
