"""Sync GitHub profile README sections (About, Open Source Contributions, Featured Projects, Technologies) and animated SVG."""

from __future__ import annotations

import html
import json
import os
import re
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

USERNAME = os.environ.get("GITHUB_ACTOR_OVERRIDE") or "arun-khatua"
ROOT = Path(__file__).resolve().parents[2]
README_PATH = ROOT / "README.md"
SVG_PATH = ROOT / "assets" / "oss-contributions.svg"

# Low-level / placeholder / scratch repos excluded from Featured Public Projects.
EXCLUDED_REPOS = {
    USERNAME.lower(),
    "shdfh",
    "arun",
    "arunkhatua",
    "realjokerworld",
    "ad-industry",
    "ad.industry",
}

PINNED_FALLBACK_DESCRIPTIONS = {
    "AGI-MCP": "Linux desktop MCP server with local approvals, tool dashboard, and live command output",
    "AI-project-analyzer-engine": "AI-powered project analysis engine and code inspection tooling",
    "java-IDE": "Desktop Java IDE and developer tooling",
    "IDE": "Custom Java IDE workspace and editor tooling",
}


def _gh_get(url: str, token: str) -> Any:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"{USERNAME}-profile-sync",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _fmt_stars(stars: int) -> str:
    if stars >= 1000:
        return f"{stars / 1000:.1f}k"
    return str(stars)


def _replace_block(text: str, marker: str, body: str) -> str:
    start = f"<!-- {marker}:START -->"
    end = f"<!-- {marker}:END -->"
    pattern = re.compile(re.escape(start) + r".*?" + re.escape(end), re.DOTALL)
    replacement = f"{start}\n\n{body.strip()}\n\n{end}"
    if not pattern.search(text):
        raise RuntimeError(f"Missing marker pair {start} ... {end} in README.md")
    return pattern.sub(lambda _m: replacement, text)


def fetch_profile_and_repos(username: str, token: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    user = _gh_get(f"https://api.github.com/users/{username}", token)
    repos = _gh_get(f"https://api.github.com/users/{username}/repos?per_page=100&sort=updated", token)
    return user, repos


def fetch_contributions(username: str, token: str) -> tuple[list[dict[str, Any]], dict[str, int]]:
    items: list[dict[str, Any]] = []
    for page in range(1, 11):
        url = (
            f"https://api.github.com/search/issues?"
            f"q=author:{username}+is:pr+-user:{username}&sort=updated&order=desc&per_page=100&page={page}"
        )
        data = _gh_get(url, token)
        batch = data.get("items", [])
        if not batch:
            break
        items.extend(batch)
        if len(items) >= int(data.get("total_count", 0)) or len(batch) < 100:
            break

    repo_stars: dict[str, int] = {}
    prs: list[dict[str, Any]] = []
    for item in items:
        repo_url = item.get("repository_url", "")
        repo_name = repo_url.split("/repos/")[-1] if "/repos/" in repo_url else ""
        if not repo_name:
            continue
        if repo_name not in repo_stars:
            try:
                repo_info = _gh_get(f"https://api.github.com/repos/{repo_name}", token)
                repo_stars[repo_name] = int(repo_info.get("stargazers_count", 0))
            except Exception:
                repo_stars[repo_name] = 0

        pr_info = item.get("pull_request") or {}
        if pr_info.get("merged_at"):
            status = "merged"
        elif item.get("state") == "open":
            status = "open"
        else:
            status = "closed"

        prs.append(
            {
                "repo": repo_name,
                "stars": repo_stars[repo_name],
                "number": item.get("number"),
                "title": (item.get("title") or "").strip(),
                "url": item.get("html_url", ""),
                "status": status,
                "updated_at": (item.get("updated_at") or "")[:10],
            }
        )

    return prs, repo_stars


def render_about_block(
    user: dict[str, Any],
    prs: list[dict[str, Any]],
    repo_stars: dict[str, int],
) -> str:
    location = (user.get("location") or "West Bengal, India").strip()
    public_repos = int(user.get("public_repos") or 0)
    merged_count = sum(1 for p in prs if p["status"] == "merged")
    open_count = sum(1 for p in prs if p["status"] == "open")

    return "\n".join(
        [
            f"I'm **Arun Khatua** from **{location}**, building AI agents, LLM tooling, Linux desktop automation, and developer IDEs.",
            "",
            "- **AI & LLM Systems**: Contributing to open-source LLM runtimes, RAG reranking, agent harnesses, and local inference tooling.",
            "- **Desktop & MCP Tooling**: Building Linux desktop automation and Model Context Protocol (MCP) servers (`AGI-MCP`, PyQt6/X11 clients, and local voice/STT/TTS pipelines).",
            "- **Developer Tools**: Designing custom IDE and static/AI code analysis engines in **Python** and **Java**.",
            f"- **Live GitHub Snapshot**: `{public_repos}` public repositories · `{len(repo_stars)}` external OSS repos contributed · `{merged_count}` merged & `{open_count}` open PRs.",
        ]
    )


def render_contributions_block(prs: list[dict[str, Any]], repo_stars: dict[str, int], synced_at: str) -> str:
    merged_count = sum(1 for p in prs if p["status"] == "merged")
    open_count = sum(1 for p in prs if p["status"] == "open")
    lines = [
        '<div align="center">',
        "",
        '<img src="./assets/oss-contributions.svg" alt="Animated Open Source Contributions" />',
        "",
        f"![Repos](https://img.shields.io/badge/Repositories-{len(repo_stars)}-00C9FF?style=for-the-badge&logo=github) "
        f"![Merged](https://img.shields.io/badge/Merged_PRs-{merged_count}-8957E5?style=for-the-badge&logo=git) "
        f"![Open](https://img.shields.io/badge/Open_PRs-{open_count}-238636?style=for-the-badge&logo=github)",
        "",
        "</div>",
        "",
        "| Repository | Stars | Pull Request | Status | Updated |",
        "| --- | :---: | --- | :---: | :---: |",
    ]
    if not prs:
        lines.append("| — | — | No external pull requests yet | — | — |")
    else:
        for pr in prs:
            repo = pr["repo"]
            stars = f"★ {_fmt_stars(pr['stars'])}"
            title = pr["title"].replace("|", "\\|")
            pr_link = f"[#{pr['number']} {title}]({pr['url']})"
            if pr["status"] == "merged":
                badge = "![Merged](https://img.shields.io/badge/Merged-8957E5?style=flat-square)"
            elif pr["status"] == "open":
                badge = "![Open](https://img.shields.io/badge/Open-238636?style=flat-square)"
            else:
                badge = "![Closed](https://img.shields.io/badge/Closed-6E7681?style=flat-square)"
            lines.append(
                f"| [{repo}](https://github.com/{repo}) | {stars} | {pr_link} | {badge} | {pr['updated_at']} |"
            )

    lines.extend(["", f"<sub>Auto-synced · Last updated: {synced_at} UTC</sub>"])
    return "\n".join(lines)


def render_featured_projects_block(repos: list[dict[str, Any]]) -> str:
    featured: list[dict[str, Any]] = []
    for repo in repos:
        if repo.get("fork"):
            continue
        name = repo.get("name") or ""
        if name.lower() in EXCLUDED_REPOS:
            continue
        desc = (repo.get("description") or "").strip() or PINNED_FALLBACK_DESCRIPTIONS.get(name, "")
        stars = int(repo.get("stargazers_count") or 0)
        topics = repo.get("topics") or []
        if not desc and stars == 0 and not topics:
            continue
        featured.append(
            {
                "name": name,
                "url": repo.get("html_url") or f"https://github.com/{USERNAME}/{name}",
                "desc": desc or "Software engineering project",
                "lang": repo.get("language") or "—",
                "stars": stars,
                "topics": topics,
                "updated": (repo.get("updated_at") or "")[:10],
            }
        )

    featured.sort(key=lambda r: (r["stars"], len(r["topics"]), r["updated"]), reverse=True)
    lines = [
        "| Project | Focus | Language | Stars |",
        "| --- | --- | :---: | :---: |",
    ]
    for r in featured[:6]:
        desc = r["desc"].replace("|", "\\|")
        lines.append(f"| [{r['name']}]({r['url']}) | {desc} | {r['lang']} | ★ {r['stars']} |")
    return "\n".join(lines)


def render_technologies_block(repos: list[dict[str, Any]]) -> str:
    # Core stack derived from active repositories & AI/Linux desktop contributions
    base_icons = [
        "python",
        "java",
        "ts",
        "js",
        "cpp",
        "bash",
        "qt",
        "django",
        "react",
        "linux",
        "git",
        "github",
        "vscode",
        "pytorch",
    ]
    lang_map = {"python": "python", "java": "java", "typescript": "ts", "javascript": "js", "c++": "cpp"}
    seen = set(base_icons)
    for r in repos:
        lang = (r.get("language") or "").lower()
        mapped = lang_map.get(lang)
        if mapped and mapped not in seen:
            base_icons.append(mapped)
            seen.add(mapped)
    icons = ",".join(base_icons[:14])
    return "\n".join(
        [
            '<div align="center">',
            "",
            f'<img src="https://skillicons.dev/icons?i={icons}&perline=7" alt="Technologies and tools" />',
            "",
            "</div>",
            "",
            "- **Languages**: Python, Java, TypeScript, JavaScript, C++, Bash",
            "- **AI & Agents**: PyTorch, LangChain, ONNX Runtime, Local LLMs (`llama.cpp`, `Unsloth`), MCP",
            "- **Desktop & Web**: PyQt6 / X11, Django REST, React, Linux / PipeWire",
        ]
    )


def render_svg(prs: list[dict[str, Any]], repo_stars: dict[str, int], synced_at: str) -> str:
    merged_count = sum(1 for p in prs if p["status"] == "merged")
    open_count = sum(1 for p in prs if p["status"] == "open")
    total_count = len(prs)
    repos_count = len(repo_stars)

    recent_rows = prs[:4]
    row_svgs: list[str] = []
    for idx, pr in enumerate(recent_rows):
        y = 148 + idx * 34
        delay = f"{idx * 0.25:.2f}s"
        if pr["status"] == "merged":
            dot_col, badge_bg, badge_fg, badge_txt = "#A855F7", "#2E1065", "#E9D5FF", "MERGED"
        elif pr["status"] == "open":
            dot_col, badge_bg, badge_fg, badge_txt = "#22C55E", "#052E16", "#BBF7D0", "OPEN"
        else:
            dot_col, badge_bg, badge_fg, badge_txt = "#94A3B8", "#1E293B", "#CBD5E1", "CLOSED"

        repo_lbl = html.escape(f"{pr['repo']} (★{_fmt_stars(pr['stars'])})")
        title_raw = pr["title"]
        if len(title_raw) > 46:
            title_raw = title_raw[:43] + "..."
        title_lbl = html.escape(f"#{pr['number']} {title_raw}")

        row_svgs.append(
            f'<g opacity="0">'
            f'<animate attributeName="opacity" from="0" to="1" dur="0.6s" begin="{delay}" fill="freeze" />'
            f'<rect x="24" y="{y - 18}" width="752" height="28" rx="7" fill="#0B192E" stroke="#164E63" stroke-width="0.8" />'
            f'<circle cx="42" cy="{y - 4}" r="4.5" fill="{dot_col}">'
            f'<animate attributeName="opacity" values="1;0.45;1" dur="2.2s" repeatCount="indefinite" />'
            f"</circle>"
            f'<text x="56" y="{y}" fill="#E2E8F0" font-family="ui-monospace,SFMono-Regular,Menlo,monospace" font-size="12" font-weight="600">{repo_lbl}</text>'
            f'<text x="315" y="{y}" fill="#94A3B8" font-family="system-ui,-apple-system,sans-serif" font-size="12">{title_lbl}</text>'
            f'<rect x="698" y="{y - 13}" width="66" height="18" rx="9" fill="{badge_bg}" />'
            f'<text x="731" y="{y}" text-anchor="middle" fill="{badge_fg}" font-family="ui-monospace,monospace" font-size="10" font-weight="700">{badge_txt}</text>'
            f"</g>"
        )

    height = 156 + max(1, len(recent_rows)) * 34 + 18
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="800" height="{height}" viewBox="0 0 800 {height}" role="img" aria-label="Open Source Contributions">
  <defs>
    <linearGradient id="bg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#071426" />
      <stop offset="55%" stop-color="#0A1E36" />
      <stop offset="100%" stop-color="#082032" />
    </linearGradient>
    <linearGradient id="rim" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#00C9FF" stop-opacity="0.85" />
      <stop offset="50%" stop-color="#38BDF8" stop-opacity="0.35" />
      <stop offset="100%" stop-color="#00C9FF" stop-opacity="0.85" />
    </linearGradient>
    <linearGradient id="scan" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#00C9FF" stop-opacity="0" />
      <stop offset="50%" stop-color="#00C9FF" stop-opacity="0.22" />
      <stop offset="100%" stop-color="#00C9FF" stop-opacity="0" />
    </linearGradient>
  </defs>

  <rect x="1" y="1" width="798" height="{height - 2}" rx="14" fill="url(#bg)" stroke="url(#rim)" stroke-width="1.5" />
  <rect x="1" y="1" width="220" height="3" rx="1.5" fill="url(#scan)">
    <animate attributeName="x" values="-220;800" dur="3.6s" repeatCount="indefinite" />
  </rect>

  <circle cx="32" cy="30" r="5" fill="#00C9FF">
    <animate attributeName="r" values="4.5;6;4.5" dur="2s" repeatCount="indefinite" />
  </circle>
  <text x="46" y="35" fill="#F8FAFC" font-family="system-ui,-apple-system,sans-serif" font-size="16" font-weight="700">Live Open Source Contributions</text>
  <text x="774" y="35" text-anchor="end" fill="#64748B" font-family="ui-monospace,monospace" font-size="11">Synced {html.escape(synced_at)} UTC</text>

  <g transform="translate(24, 52)">
    <rect width="176" height="62" rx="10" fill="#0D223D" stroke="#164E63" />
    <text x="16" y="25" fill="#94A3B8" font-family="system-ui,sans-serif" font-size="11">Repositories</text>
    <text x="16" y="49" fill="#00C9FF" font-family="ui-monospace,monospace" font-size="22" font-weight="700">{repos_count}</text>
  </g>
  <g transform="translate(216, 52)">
    <rect width="176" height="62" rx="10" fill="#0D223D" stroke="#164E63" />
    <text x="16" y="25" fill="#94A3B8" font-family="system-ui,sans-serif" font-size="11">Merged PRs</text>
    <text x="16" y="49" fill="#C084FC" font-family="ui-monospace,monospace" font-size="22" font-weight="700">{merged_count}</text>
  </g>
  <g transform="translate(408, 52)">
    <rect width="176" height="62" rx="10" fill="#0D223D" stroke="#164E63" />
    <text x="16" y="25" fill="#94A3B8" font-family="system-ui,sans-serif" font-size="11">Open PRs</text>
    <text x="16" y="49" fill="#4ADE80" font-family="ui-monospace,monospace" font-size="22" font-weight="700">{open_count}</text>
  </g>
  <g transform="translate(600, 52)">
    <rect width="176" height="62" rx="10" fill="#0D223D" stroke="#164E63" />
    <text x="16" y="25" fill="#94A3B8" font-family="system-ui,sans-serif" font-size="11">Total PRs</text>
    <text x="16" y="49" fill="#F8FAFC" font-family="ui-monospace,monospace" font-size="22" font-weight="700">{total_count}</text>
  </g>

  {''.join(row_svgs)}
</svg>
"""


def main() -> None:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""
    user, repos = fetch_profile_and_repos(USERNAME, token)
    prs, repo_stars = fetch_contributions(USERNAME, token)
    synced_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")

    SVG_PATH.parent.mkdir(parents=True, exist_ok=True)
    SVG_PATH.write_text(render_svg(prs, repo_stars, synced_at), encoding="utf-8")

    readme = README_PATH.read_text(encoding="utf-8")
    readme = _replace_block(readme, "ABOUT_ME", render_about_block(user, prs, repo_stars))
    readme = _replace_block(readme, "OSS_CONTRIBUTIONS", render_contributions_block(prs, repo_stars, synced_at))
    readme = _replace_block(readme, "FEATURED_PROJECTS", render_featured_projects_block(repos))
    readme = _replace_block(readme, "TECHNOLOGIES", render_technologies_block(repos))
    README_PATH.write_text(readme, encoding="utf-8")
    print(f"Synced profile: {len(prs)} PRs across {len(repo_stars)} repos, {len(repos)} total public repos.")


if __name__ == "__main__":
    main()
