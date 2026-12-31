"""Render both profile cards from a complete, read-only API snapshot."""
import json
import re
import subprocess
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
FIELDS = ("totalCommitContributions", "totalPullRequestContributions",
          "totalIssueContributions", "totalRepositoriesWithContributedCommits")


def fetch():
    query = Path(__file__).with_name("profile.graphql").read_text()
    result = subprocess.run(
        ["gh", "api", "graphql", "--paginate", "--slurp", "-f", "query=" + query],
        check=True, capture_output=True, timeout=90,
    )
    return json.loads(result.stdout)


def collect(pages):
    sizes, colors, seen = Counter(), {}, set()
    if not pages:
        raise ValueError("No pages")
    for index, page in enumerate(pages):
        if page.get("errors"):
            raise ValueError("Partial API response")
        user = page["data"]["user"]
        if index == 0:
            counts = [user["contributionsCollection"][key] for key in FIELDS]
            if any(type(n) is not int or n < 0 for n in counts):
                raise ValueError("Invalid contribution counts")
        repos = user["repositories"]
        if repos["pageInfo"]["hasNextPage"] is not (index < len(pages) - 1):
            raise ValueError("Incomplete repository pagination")
        for repo in repos["nodes"]:
            if repo["id"] in seen:
                raise ValueError("Repeated repository")
            seen.add(repo["id"])
            languages = repo["languages"]
            if len(languages["edges"]) != languages["totalCount"]:
                raise ValueError("Incomplete language data")
            for edge in languages["edges"]:
                name, color = edge["node"]["name"], edge["node"]["color"] or "#808080"
                if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
                    raise ValueError("Invalid color")
                if type(edge["size"]) is not int or edge["size"] <= 0 or not name:
                    raise ValueError("Invalid language data")
                sizes[name] += edge["size"]
                colors[name] = color
    if len(seen) != repos["totalCount"] or not sizes:
        raise ValueError("Empty or incomplete repository data")
    return counts, sizes, colors


def text(x, y, value, size=14, color="#e6edf3", weight=500, anchor="start"):
    return (f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" '
            f'font-weight="{weight}" text-anchor="{anchor}">{escape(str(value))}</text>')


def card(title, subtitle, body):
    return "\n".join([
        '<svg xmlns="http://www.w3.org/2000/svg" width="390" height="192" '
        'viewBox="0 0 390 192" font-family="Arial, sans-serif">',
        '<rect x=".5" y=".5" width="389" height="191" rx="8" fill="#0d1117" stroke="#30363d"/>',
        text(21, 33, title, 19, "#58a6ff", 700), text(21, 55, subtitle, 13, "#a5b3c3"),
        *body, "</svg>", ""
    ])


def stats(counts):
    icons = [
        "M1 9H5M13 9H17M13 9a4 4 0 1 1-8 0a4 4 0 1 1 8 0",
        "M4 6v10M6 4a2 2 0 1 1-4 0a2 2 0 1 1 4 0M16 14a2 2 0 1 1-4 0a2 2 0 1 1 4 0M14 12V6Q14 4 12 4H9M11 2L9 4L11 6",
        "M16 9a7 7 0 1 1-14 0a7 7 0 1 1 14 0M9 9h.1"
    ]
    body = []
    for i, name in enumerate(["Commits", "Pull requests", "Issues"]):
        y = 91 + 34 * i
        body.extend([
            f'<path transform="translate(20 {y-14})" stroke="#58a6ff" stroke-width="1.8" '
            f'stroke-linecap="round" stroke-linejoin="round" fill="none" d="{icons[i]}"/>',
            text(49, y, name, 15), text(204, y, counts[i], 16, "#f0f6fc", 700, "end")
        ])
    body.extend([
        '<circle cx="301" cy="119" r="47" stroke="#254970" stroke-width="5" fill="none"/>',
        '<circle cx="301" cy="119" r="47" stroke="#58a6ff" stroke-width="5" fill="none" stroke-dasharray="5 5"/>',
        text(301, 121, counts[3], 32, "#f0f6fc", 700, "middle"),
        text(301, 141, "repos", 13, "#b1bfd1", 500, "middle")
    ])
    return card("GitHub Stats", "Contributions · Last 12 months", body)


def languages(sizes, colors):
    rows = sorted(sizes.items(), key=lambda row: (-row[1], row[0]))
    if len(rows) > 4:
        rows = rows[:3] + [("Other", sum(n for _, n in rows[3:]))]
    body = ['<clipPath id="bar"><rect x="21" y="79" width="348" height="12" rx="6"/></clipPath>']
    x = 21
    for i, (name, amount) in enumerate(rows):
        fraction = amount / sum(sizes.values())
        width = 348 * fraction
        color = colors.get(name, "#808080")
        body.append(f'<rect clip-path="url(#bar)" x="{x:.4f}" y="79" width="{width:.4f}" height="12" fill="{color}"/>')
        x += width
        u, y = 28 + 186 * (i % 2), 124 + 34 * (i // 2)
        body.extend([
            f'<circle cx="{u}" cy="{y-5}" r="6" fill="{color}"/>',
            text(u+14, y, name if len(name) <= 11 else name[:10] + "…"),
            text(u+154, y, f"{100*fraction:.2f}%", 14, "#c9d1d9", 600, "end")
        ])
    return card("Most Used Languages", "Public repositories · By code size", body)


def update(pages, directory):
    counts, sizes, colors = collect(pages)
    cards = {"stats.svg": stats(counts), "languages.svg": languages(sizes, colors)}
    for svg in cards.values():
        ElementTree.fromstring(svg)
    for name, svg in cards.items():
        (directory / name).write_text(svg, encoding="utf-8")


if __name__ == "__main__":
    update(fetch(), ROOT / "assets")
