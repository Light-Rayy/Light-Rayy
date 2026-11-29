#!/usr/bin/env python3
"""Light-Rayy profile telemetry.

Builds two self-hosted SVG cards for the README from the GitHub GraphQL API:

    assets/stats-card.svg   repos, stars, followers, contributions, streaks
    assets/langs-card.svg   top languages by code size

Standard library only. Needs a GITHUB_TOKEN (the Profile Sync workflow provides one).
Run with --placeholder to write the empty-state cards instead (no network needed).
If the API call fails the script exits with an error and leaves the old cards untouched.
"""

import datetime as dt
import json
import os
import sys
import urllib.request
from html import escape as esc
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
USER = os.environ.get("GH_USER", "Light-Rayy")

# ---- theme -----------------------------------------------------------------
BG, BG2, GRID = "#0D101B", "#151B30", "#1E2742"
CY, PK, PU, BL, GR, YL, OR = "#00F0FF", "#FF2A85", "#9D4EDD", "#3A86FF", "#2BFF88", "#FFD60A", "#FF8A00"
TX, MU = "#E8EAF0", "#9298A5"
MONO = "'Courier New',Consolas,'DejaVu Sans Mono',monospace"
LANG_COLORS = [CY, PK, PU, BL, GR, YL, OR]
OTHER_COLOR = "#5B6378"

QUERY = """
query($login: String!) {
  user(login: $login) {
    followers { totalCount }
    repositories(ownerAffiliations: [OWNER], isFork: false, privacy: PUBLIC, first: 100) {
      totalCount
      nodes {
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name } }
        }
      }
    }
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""


# ---- data ------------------------------------------------------------------
def fetch(login, token):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={
            "Authorization": f"bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "light-rayy-profile-sync",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        payload = json.load(resp)
    user = (payload.get("data") or {}).get("user")
    if payload.get("errors") or not user:
        raise RuntimeError(f"GitHub API error: {payload.get('errors') or 'user not found'}")
    return user


def summarize(user):
    repos = user["repositories"]["nodes"]
    langs = {}
    for repo in repos:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            langs[name] = langs.get(name, 0) + edge["size"]
    ranked = sorted(langs.items(), key=lambda kv: kv[1], reverse=True)
    top, rest = ranked[:6], sum(size for _, size in ranked[6:])
    if rest:
        top.append(("Other", rest))

    cal = user["contributionsCollection"]["contributionCalendar"]
    days = sorted(
        (d for week in cal["weeks"] for d in week["contributionDays"]),
        key=lambda d: d["date"],
    )
    i = len(days) - 1
    if i >= 0 and days[i]["contributionCount"] == 0:
        i -= 1  # today may simply not have a commit yet
    current = 0
    while i >= 0 and days[i]["contributionCount"] > 0:
        current += 1
        i -= 1
    best = run = 0
    for d in days:
        run = run + 1 if d["contributionCount"] > 0 else 0
        best = max(best, run)

    return {
        "repos": user["repositories"]["totalCount"],
        "stars": sum(r["stargazerCount"] for r in repos),
        "followers": user["followers"]["totalCount"],
        "contribs": cal["totalContributions"],
        "streak": current,
        "best": best,
        "langs": top,
        "synced": dt.datetime.now(dt.timezone.utc).strftime("%d %b %Y · %H:%M UTC"),
    }


# ---- rendering -------------------------------------------------------------
def frame(w, h, title, body):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{esc(title)}">
  <title>{esc(title)}</title>
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{BG}"/><stop offset="1" stop-color="{BG2}"/></linearGradient>
    <pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse"><path d="M40 0H0V40" fill="none" stroke="{GRID}" stroke-width="1" opacity=".6"/></pattern>
    <linearGradient id="brand" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{CY}"/><stop offset=".55" stop-color="{PU}"/><stop offset="1" stop-color="{PK}"/></linearGradient>
    <linearGradient id="spec" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{PK}"/><stop offset=".17" stop-color="{OR}"/><stop offset=".33" stop-color="{YL}"/><stop offset=".5" stop-color="{GR}"/><stop offset=".66" stop-color="{CY}"/><stop offset=".83" stop-color="{BL}"/><stop offset="1" stop-color="{PU}"/></linearGradient>
  </defs>
  <rect width="{w}" height="{h}" rx="14" fill="url(#bg)"/>
  <rect width="{w}" height="{h}" rx="14" fill="url(#grid)" opacity=".7"/>
  <rect x=".75" y=".75" width="{w - 1.5}" height="{h - 1.5}" rx="14" fill="none" stroke="{GRID}" stroke-width="1.5"/>
{body}
</svg>
"""


def head(title, right):
    return (
        f'  <text x="40" y="54" font-family="{MONO}" font-size="26" font-weight="700" letter-spacing="3" fill="{CY}">{esc(title)}</text>\n'
        f'  <text x="1160" y="54" text-anchor="end" font-family="{MONO}" font-size="19" fill="{MU}">{esc(right)}</text>\n'
        f'  <rect x="40" y="68" width="1120" height="2" rx="1" fill="url(#spec)" opacity=".75"/>\n'
    )


def render_stats(s=None):
    w, h = 1200, 388
    dash = s is None
    val = lambda key: "--" if dash else f"{s[key]:,}"
    tiles = [
        ("PUBLIC REPOS", val("repos")),
        ("TOTAL STARS", val("stars")),
        ("FOLLOWERS", val("followers")),
        ("CONTRIBUTIONS · 1Y", val("contribs")),
        ("CURRENT STREAK · DAYS", val("streak")),
        ("LONGEST STREAK · DAYS", val("best")),
    ]
    accents = [CY, PK, PU]
    tw, th, gap = 360, 104, 20
    out = [head("GITHUB TELEMETRY", f"@{USER}")]
    for i, (label, value) in enumerate(tiles):
        x = 40 + (i % 3) * (tw + gap)
        y = 94 + (i // 3) * (th + gap)
        c = accents[i % 3]
        out.append(f'  <rect x="{x}" y="{y}" width="{tw}" height="{th}" rx="12" fill="{BG}" fill-opacity=".75" stroke="{c}" stroke-opacity=".55" stroke-width="1.5"/>')
        out.append(f'  <rect x="{x}" y="{y + 20}" width="5" height="{th - 40}" rx="2.5" fill="{c}"/>')
        out.append(f'  <text x="{x + 28}" y="{y + 36}" font-family="{MONO}" font-size="17" letter-spacing="1" fill="{MU}">{esc(label)}</text>')
        out.append(f'  <text x="{x + 28}" y="{y + 85}" font-family="{MONO}" font-size="48" font-weight="700" fill="url(#brand)">{esc(value)}</text>')
    note = "awaiting first sync · run the Profile Sync workflow once" if dash else f"auto-synced · {s['synced']}"
    out.append(f'  <text x="600" y="{h - 22}" text-anchor="middle" font-family="{MONO}" font-size="16" letter-spacing="1" fill="{MU}">{esc(note)}</text>')
    return frame(w, h, "GitHub telemetry: repositories, stars, followers, contributions and streaks", "\n".join(out))


def render_langs(s=None):
    w = 1200
    out = [head("TOP LANGUAGES", "by code size · public repos")]
    bar_x, bar_y, bar_w, bar_h = 40, 92, 1120, 30
    out.append(f'  <clipPath id="barclip"><rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="15"/></clipPath>')
    langs = (s or {}).get("langs") or []
    total = sum(size for _, size in langs)

    if not langs or total == 0:
        out.append(f'  <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="15" fill="{GRID}"/>')
        msg = "awaiting first sync · run the Profile Sync workflow once" if s is None else "no public code to measure yet"
        out.append(f'  <text x="600" y="168" text-anchor="middle" font-family="{MONO}" font-size="19" fill="{MU}">{esc(msg)}</text>')
        return frame(w, 220, "Top languages by code size", "\n".join(out))

    x = bar_x
    segs, legend = [], []
    for i, (name, size) in enumerate(langs):
        color = OTHER_COLOR if name == "Other" else LANG_COLORS[i % len(LANG_COLORS)]
        seg_w = bar_w * size / total
        segs.append(f'<rect x="{x:.2f}" y="{bar_y}" width="{seg_w + 0.5:.2f}" height="{bar_h}" fill="{color}"/>')
        x += seg_w
        pct = f"{size / total * 100:.1f}%"
        col, row = i % 4, i // 4
        lx, ly = 40 + col * 280, 168 + row * 40
        label = name if len(name) <= 15 else name[:14] + "…"
        legend.append(f'  <circle cx="{lx + 8}" cy="{ly - 6}" r="7" fill="{color}"/>')
        legend.append(f'  <text x="{lx + 24}" y="{ly}" font-family="{MONO}" font-size="19" fill="{TX}">{esc(label)}</text>')
        legend.append(f'  <text x="{lx + 250}" y="{ly}" text-anchor="end" font-family="{MONO}" font-size="17" fill="{MU}">{pct}</text>')
    out.append('  <g clip-path="url(#barclip)">' + "".join(segs) + "</g>")
    out.extend(legend)
    rows = (len(langs) + 3) // 4
    return frame(w, 168 + (rows - 1) * 40 + 40, "Top languages by code size", "\n".join(out))


# ---- main ------------------------------------------------------------------
def main():
    ASSETS.mkdir(exist_ok=True)
    stats = None
    if "--placeholder" not in sys.argv:
        token = os.environ.get("GITHUB_TOKEN")
        if not token:
            sys.exit("GITHUB_TOKEN is not set (use --placeholder for empty-state cards).")
        stats = summarize(fetch(USER, token))
    (ASSETS / "stats-card.svg").write_text(render_stats(stats), encoding="utf-8")
    (ASSETS / "langs-card.svg").write_text(render_langs(stats), encoding="utf-8")
    print("stats-card.svg and langs-card.svg written", "(placeholder)" if stats is None else "(live data)")


if __name__ == "__main__":
    main()
