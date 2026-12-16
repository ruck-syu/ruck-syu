"""Run with an authenticated GitHub CLI: python3 .github/profile_summary.py USERNAME."""

import json
import subprocess
import sys
from collections import Counter
from datetime import date
from xml.etree import ElementTree as ET

QUERY = """
query($login: String!, $endCursor: String) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar { weeks { contributionDays { date } } }
      totalRepositoryContributions
      commitContributionsByRepository(maxRepositories: 100) {
        repository { primaryLanguage { name } }
        contributions { totalCount }
      }
    }
    pullRequests { totalCount }
    merged: pullRequests(states: MERGED) { totalCount }
    repositories(first: 100, after: $endCursor, ownerAffiliations: OWNER, privacy: PUBLIC) {
      nodes { stargazerCount forkCount }
      pageInfo { hasNextPage endCursor }
    }
  }
}
"""

COLORS = ("#6592b1", "#8dbab7", "#c0d9d1", "#ef896c", "#e3bc79", "#738194")
WHITE, MUTED = "#f2f2e9", "#b6c8d2"


def fetch(login):
    pages = json.loads(subprocess.check_output([
        "gh", "api", "graphql", "--paginate", "--slurp",
        "-f", f"login={login}", "-f", f"query={QUERY}",
    ]))
    user = pages[0]["data"]["user"]
    repos = [repo for page in pages for repo in page["data"]["user"]["repositories"]["nodes"]]
    return user, repos


def languages(activity):
    counts = Counter()
    total = 0
    for row in activity["commitContributionsByRepository"]:
        language = row["repository"]["primaryLanguage"]
        commits = row["contributions"]["totalCount"]
        total += commits
        if language and commits:
            counts[language["name"]] += commits

    top = counts.most_common(5)
    # Other includes commits to repositories with no primary language.
    other = total - sum(count for _, count in top)
    return top + ([("Other", other)] if other else [])


def render(user, repos):
    activity = user["contributionsCollection"]
    weeks = activity["contributionCalendar"]["weeks"]
    start = date.fromisoformat(weeks[0]["contributionDays"][0]["date"])
    end = date.fromisoformat(weeks[-1]["contributionDays"][-1]["date"])
    svg = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", width="800",
                     height="302", viewBox="0 0 800 302")
    ET.SubElement(svg, "rect", width="800", height="302", fill="#101a23")

    def text(x, y, value, size=16, color=MUTED, serif=False, **attrs):
        font = "Georgia,serif" if serif else "Arial,sans-serif"
        ET.SubElement(svg, "text", x=str(x), y=str(y), fill=color, **{
            "font-size": str(size), "font-family": font, **attrs,
        }).text = str(value)

    text(34, 45, "Commits by repository language", 26, WHITE, serif=True)
    text(766, 43, f"{start:%b %d, %Y} – {end:%b %d, %Y}", 15, **{"text-anchor": "end"})

    groups = languages(activity)
    total = sum(count for _, count in groups)
    if not total:
        text(34, 116, "No commits during this period")
    # Leave a two-pixel gap between adjacent segments.
    available = 732 - 2 * (len(groups) - 1)
    x = 34
    for i, (name, count) in enumerate(groups):
        color = COLORS[i]
        right = x + available * count / total
        ET.SubElement(svg, "path", d=f"M{x:.2f} 77H{right:.2f}", stroke=color,
                      **{"stroke-width": "16"})
        x = right + 2
        label = 50 + i * 125
        ET.SubElement(svg, "circle", cx=str(label - 11), cy="116", r="5", fill=color)
        fit = {"textLength": "100", "lengthAdjust": "spacingAndGlyphs"} if len(name) > 12 else {}
        text(label, 121, name, 16, WHITE, **fit)
        text(label, 144, count)

    created = activity["totalRepositoryContributions"]
    noun = "repository" if created == 1 else "repositories"
    text(34, 182, f"{created} {noun} created during this period", 15)
    ET.SubElement(svg, "path", d="M34 201H766", stroke="#344550")

    # The bottom row uses account totals without a date filter.
    prs, merged = user["pullRequests"]["totalCount"], user["merged"]["totalCount"]
    text(34, 248, f"{merged / prs:.2%}" if prs else "—", 32, WHITE, serif=True)
    text(34, 274, f"{merged} of {prs} pull requests merged")
    for left, key, title in [(405, "stargazerCount", "Stars received"), (612, "forkCount", "Forks received")]:
        text(left, 248, sum(repo[key] for repo in repos), 32, WHITE, serif=True)
        text(left, 274, title)

    ET.indent(svg)
    return ET.tostring(svg, encoding="unicode")


if __name__ == "__main__":
    print(render(*fetch(sys.argv[1])))
