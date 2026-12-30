"""Build the site into dist/.

    python build.py                     build, reading daily-security from ../daily-security or ~/daily-security
    python build.py --practice PATH     where the daily-security checkout is
    python build.py --base /name        when the site is served under a path
    python build.py --serve             build, then preview at http://127.0.0.1:8000

Content:
    site.json            title, description, links, address of the site
    profile.json         about, experience, education, skills (blank parts are left out)
    content/projects/    one markdown file per project, with front matter
    content/posts/       blog posts; the Blog link appears once there is one
    daily-security       finished entries become the Practice section

Entries from daily-security go through the same checks as `daily.py post`
(flags, lab addresses, keys, big files). If a finished entry trips one, the
build stops rather than publishing it. Screenshots can't be checked.
"""

import argparse
import html
import json
import os
import re
import shutil
import sys
from datetime import date, datetime, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import md

ROOT = Path(__file__).resolve().parent
IMAGES = {".png", ".jpg", ".jpeg", ".gif", ".webp"}  # no svg, it can carry scripts
TEXT_FILES = {".py", ".sh", ".txt", ".json", ".http", ".js", ".c", ".cpp", ".rs", ".go"}
LABELS = {"cylab": "CyLab", "portswigger": "PortSwigger", "poc": "PoC"}
PIECES = list(LABELS)

ICONS = {
    "sun": '<svg class="sun" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>',
    "moon": '<svg class="moon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>',
    "arrow": '<span class="arrow" aria-hidden="true">→</span>',
    "out": '<svg class="go" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M7 17 17 7M8 7h9v9"/></svg>',
}


def load_json(name):
    path = ROOT / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def esc(text):
    return html.escape(str(text), quote=True)


def find_practice(given):
    for candidate in [given, os.environ.get("DAILY_SECURITY"), ROOT.parent / "daily-security", Path.home() / "daily-security"]:
        if candidate and (Path(candidate) / "daily.py").is_file():
            return Path(candidate).resolve()
    return None


class Site:
    def __init__(self, base, out, practice):
        self.base = base.rstrip("/")
        self.out = out
        self.cfg = {"name": "Kedar Sivaramakrishnan", "title": "Kedar Sivaramakrishnan", "tagline": "", "description": "",
                    "url": "", "github": "", "linkedin": "", "email": "", **load_json("site.json")}
        self.profile = load_json("profile.json")
        self.practice_dir = practice
        self.daily = None
        self.entries, self.projects, self.posts, self.skipped = [], [], [], []
        self.today = date.today()

    # ------------------------------------------------------------ helpers

    def u(self, path=""):
        return f"{self.base}/{path}"

    @property
    def name(self):
        return self.profile.get("name") or self.cfg["name"]

    def links(self):
        profile_links = self.profile.get("links", {})
        github = profile_links.get("github") or self.cfg["github"]
        linkedin = profile_links.get("linkedin") or self.cfg["linkedin"]
        return [(n, l) for n, l in (("GitHub", github), ("LinkedIn", linkedin)) if l]

    def write(self, path, text):
        target = self.out / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8", newline="\n")

    # ------------------------------------------------------------ collecting

    def collect_practice(self):
        if not self.practice_dir:
            print("daily-security not found, leaving out the Practice section")
            return []
        sys.path.insert(0, str(self.practice_dir))
        import daily  # the repo's own script, so "finished" and the leak checks mean the same thing
        self.daily = daily
        problems = []
        field = re.compile(r"^- \*\*(?:Topic|Category):\*\*\s*(.+)$", re.M)
        for readme in sorted(self.practice_dir.glob("entries/*/*/README.md")):
            folder = readme.parent
            piece, day = folder.name, folder.parent.name
            if piece not in LABELS:
                continue
            try:
                when = date.fromisoformat(day)
            except ValueError:
                continue
            if not daily.is_finished(folder):
                self.skipped.append(f"{day}/{piece}")
                continue
            problems += daily.find_leaks(folder)
            text = daily.read(readme)
            topic = field.search(text)
            self.entries.append({"date": when, "piece": piece, "folder": folder, "title": daily.title_of(folder),
                                 "summary": daily.lesson_from(folder), "text": text,
                                 "topic": topic[1].strip() if topic else "", "path": f"practice/{day}/{piece}/"})
        self.entries.sort(key=lambda e: (e["date"], PIECES.index(e["piece"])), reverse=True)
        return problems

    def collect_content(self):
        for kind, bucket in (("projects", self.projects), ("posts", self.posts)):
            for file in sorted((ROOT / "content" / kind).glob("*.md")):
                meta, body = md.front_matter(file.read_text(encoding="utf-8"))
                if "FILL ME IN" in body:
                    self.skipped.append(f"{kind}/{file.name}")
                    continue
                bucket.append({
                    "slug": file.stem, "file": file, "body": body,
                    "title": meta.get("title") or md.first_heading(body, file.stem),
                    "summary": meta.get("summary") or md.first_paragraph(body),
                    "repo": meta.get("repo", ""), "link": meta.get("link", ""),
                    "tags": [t.strip() for t in meta.get("tags", "").split(",") if t.strip()],
                    "date": date.fromisoformat(meta["date"]) if meta.get("date") else None,
                    "order": int(meta.get("order", 50)),
                    "path": f"{kind}/{file.stem}/",
                })
        self.projects.sort(key=lambda p: (p["order"], p["title"]))
        self.posts.sort(key=lambda p: p["date"] or date.min, reverse=True)

    # ------------------------------------------------------------ practice numbers

    def counts(self):
        per_day = {}
        for e in self.entries:
            per_day[e["date"]] = per_day.get(e["date"], 0) + 1
        return per_day

    def streak(self):
        full = {d for d, n in self.counts().items() if n == len(PIECES)}
        day = self.today if self.today in full else self.today.fromordinal(self.today.toordinal() - 1)
        streak = 0
        while day in full:
            streak += 1
            day = day.fromordinal(day.toordinal() - 1)
        return streak

    def full_days(self):
        return sum(1 for n in self.counts().values() if n == len(PIECES))

    def heatmap(self, weeks):
        counts = self.counts()
        step, size = 15, 12
        start = self.today.fromordinal(self.today.toordinal() - self.today.weekday() - (weeks - 1) * 7)
        left, top = 26, 16
        width, height = left + weeks * step, top + 7 * step
        parts = [f'<svg class="heat" viewBox="0 0 {width} {height}" style="max-width:{int(width * 1.45)}px" role="img" aria-label="Finished practice entries, last {weeks} weeks">']
        for row, label in ((0, "Mon"), (2, "Wed"), (4, "Fri")):
            parts.append(f'<text x="0" y="{top + row * step + 10}">{label}</text>')
        last_month = None
        for col in range(weeks):
            first = start.fromordinal(start.toordinal() + col * 7)
            if first.month != last_month and first.day <= 7:
                parts.append(f'<text x="{left + col * step}" y="9">{first:%b}</text>')
            last_month = first.month
            for row in range(7):
                day = start.fromordinal(start.toordinal() + col * 7 + row)
                if day > self.today:
                    continue
                n = counts.get(day, 0)
                level = min(n, 3)
                tip = f"{day}: {n} finished" if n else f"{day}: nothing"
                parts.append(f'<rect class="c{level}" x="{left + col * step}" y="{top + row * step}" width="{size}" height="{size}" '
                             f'style="--i:{col}"><title>{tip}</title></rect>')
        parts.append("</svg>")
        return "".join(parts)

    LEGEND = '<div class="heat-legend">less <i></i><i class="c1"></i><i class="c2"></i><i class="c3"></i> more</div>'

    # ------------------------------------------------------------ layout

    def layout(self, title, body, path="", description="", home=False, kind="website"):
        cfg = self.cfg
        full = f"{title} · {cfg['title']}" if title else cfg["title"]
        description = description or cfg["description"] or self.profile.get("headline", "")
        canonical = f'<link rel="canonical" href="{esc(cfg["url"].rstrip("/") + "/" + path)}">' if cfg["url"] else ""
        nav = [("Practice", "practice/")] if self.entries else []
        nav.append(("Projects", "projects/"))
        if self.posts:
            nav.append(("Blog", "blog/"))
        nav_html = "".join(f'<a href="{self.u(p)}"{" aria-current=page" if path.startswith(p) else ""}>{n}</a>' for n, p in nav)
        foot_links = "".join(f'<a href="{esc(l)}" rel="me noopener">{n}</a>' for n, l in self.links())
        intro = 'true' if home else 'false'
        overlay = ""
        if home:
            letters = "".join(f'<span style="--i:{i}" aria-hidden="true">{c}</span>' for i, c in enumerate("Hello."))
            overlay = (f'<div class="intro-overlay" aria-hidden="true"><div class="hello">{letters}</div><div class="line"></div>'
                       f'<div class="skip-hint">click or press any key to skip</div></div>')
        return f"""<!doctype html>
<html lang="en" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(full)}</title>
<meta name="description" content="{esc(description)}">
<meta name="theme-color" content="#0a0a0c">
<meta property="og:title" content="{esc(full)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:type" content="{kind}">
<meta name="twitter:card" content="summary">
{canonical}
<link rel="icon" href="{self.u("favicon.svg")}" type="image/svg+xml">
<script>(function(){{var d=document.documentElement;d.classList.add("js");try{{var t=localStorage.getItem("theme");
d.dataset.theme=t||(matchMedia("(prefers-color-scheme: light)").matches?"light":"dark");
if({intro}&&!sessionStorage.getItem("seen")&&!matchMedia("(prefers-reduced-motion: reduce)").matches)d.classList.add("intro")}}catch(e){{}}}})()</script>
<link rel="stylesheet" href="{self.u("style.css")}">
<script src="{self.u("site.js")}" defer></script>
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<div class="progress" aria-hidden="true"></div>
{overlay}
<header class="site-header"><div class="wrap">
<a class="brand" href="{self.u()}"><span class="mark">{esc(self.initials())}</span><span class="brand-name">{esc(self.name)}</span></a>
<nav class="nav" aria-label="Main">{nav_html}</nav>
<button class="icon-btn" data-theme-toggle aria-label="Switch between light and dark">{ICONS["sun"]}{ICONS["moon"]}</button>
</div></header>
<main id="main">
{body}
</main>
<footer class="site-footer"><div class="wrap">
<div>{foot_links}</div>
<div>© {self.today.year} {esc(self.name)}. No trackers, no cookies.</div>
</div></footer>
</body>
</html>
"""

    def initials(self):
        return "".join(w[0] for w in self.name.split()[:2]).upper()

    def card(self, href, kicker, title, summary="", tags=(), when="", external=False, delay=0):
        tag_html = f'<div class="tags">{"".join(f"<span class=tag>{esc(t)}</span>" for t in tags)}</div>' if tags else ""
        summary = summary if len(summary) <= 170 else summary[:167].rsplit(" ", 1)[0] + "..."
        return (f'<li class="reveal" style="--d:{delay}"><a class="card" href="{esc(href)}">'
                f'<div class="kicker">{esc(kicker)}{f"<time>{esc(when)}</time>" if when else ""}</div>'
                f'{ICONS["out"] if external else ""}<h3>{esc(title)}</h3>'
                f'{f"<p>{esc(summary)}</p>" if summary else ""}{tag_html}</a></li>')

    # ------------------------------------------------------------ pages

    def home(self):
        p = self.profile
        words, i = [], 0
        for word in self.name.split():
            letters = ""
            for ch in word:
                letters += f'<span class="ch" style="--i:{i}">{esc(ch)}</span>'
                i += 1
            words.append(f'<span class="word" aria-hidden="true">{letters}</span>')
        headline = p.get("headline") or self.cfg["tagline"]
        meta = " ".join(f"<span>{esc(x)}</span>" for x in (p.get("location"),) if x)
        buttons = []
        if self.entries:
            buttons.append(f'<a class="btn primary" href="{self.u("practice/")}">The daily practice {ICONS["arrow"]}</a>')
        buttons.append(f'<a class="btn" href="{self.u("projects/")}">Projects</a>')
        for n, l in self.links():
            buttons.append(f'<a class="btn" href="{esc(l)}" rel="me noopener">{n}</a>')
        hero = f"""<section class="hero"><div class="aurora" aria-hidden="true"><i></i><i></i><i></i></div>
<div class="grid-bg" aria-hidden="true"></div><div class="spot" aria-hidden="true"></div>
<div class="wrap">
<p class="eyebrow rise">Hello, I'm</p>
<h1 class="name"><span class="sr-only">{esc(self.name)}</span>{"".join(words)}</h1>
{f'<p class="headline rise" style="--d:1">{esc(headline)}</p>' if headline else ""}
{f'<p class="meta-line rise" style="--d:2">{meta}</p>' if meta else ""}
<div class="cta rise" style="--d:3">{"".join(buttons)}</div>
</div><div class="scroll-hint" aria-hidden="true"></div></section>"""

        sections = [hero]
        about = [x.strip() for x in re.split(r"\n\s*\n", p.get("about", "")) if x.strip()]
        if about:
            paras = "".join(f"<p>{md.inline(x)}</p>" for x in about)
            sections.append(f'<section id="about"><div class="wrap"><div class="section-head"><h2>About</h2></div><div class="about reveal">{paras}</div></div></section>')
        if self.entries:
            sections.append(self.practice_teaser())
        if self.projects:
            cards = "".join(self.card(self.u(x["path"]), "Project", x["title"], x["summary"], x["tags"], delay=n) for n, x in enumerate(self.projects))
            sections.append(f'<section><div class="wrap"><div class="section-head"><h2>Projects</h2><a href="{self.u("projects/")}">All projects →</a></div><ul class="cards">{cards}</ul></div></section>')
        if self.posts:
            cards = "".join(self.card(self.u(x["path"]), "Post", x["title"], x["summary"], when=f"{x['date']:%d %b %Y}" if x["date"] else "", delay=n) for n, x in enumerate(self.posts[:3]))
            sections.append(f'<section><div class="wrap"><div class="section-head"><h2>Writing</h2><a href="{self.u("blog/")}">All posts →</a></div><ul class="cards">{cards}</ul></div></section>')

        exp, edu, skills = p.get("experience", []), p.get("education", []), p.get("skills", [])
        if exp or edu:
            def items(rows, head, sub):
                out = ""
                for n, r in enumerate(rows):
                    when = f'<div class="when">{esc(r["period"])}</div>' if r.get("period") else ""
                    about = f'<p>{md.inline(r["description"])}</p>' if r.get("description") else ""
                    out += (f'<li class="reveal" style="--d:{n}"><h3>{esc(r.get(head, ""))}</h3>'
                            f'<div class="where">{esc(r.get(sub, ""))}</div>{when}{about}</li>')
                return f'<ul class="timeline">{out}</ul>'
            left = f'<div><div class="section-head"><h2>Experience</h2></div>{items(exp, "title", "company")}</div>' if exp else ""
            right = f'<div><div class="section-head"><h2>Education</h2></div>{items(edu, "school", "degree")}</div>' if edu else ""
            sections.append(f'<section><div class="wrap"><div class="two">{left}{right}</div></div></section>')
        if skills:
            chips = "".join(f'<li class="reveal" style="--d:{min(n, 12) // 2}">{esc(s)}</li>' for n, s in enumerate(skills))
            sections.append(f'<section><div class="wrap"><div class="section-head"><h2>Skills</h2></div><ul class="chips">{chips}</ul></div></section>')
        self.write("index.html", self.layout("", "\n".join(sections), "", home=True))

    def practice_teaser(self):
        latest = "".join(self.card(self.u(e["path"]), LABELS[e["piece"]], e["title"], e["summary"], when=f"{e['date']:%d %b}", delay=n)
                         for n, e in enumerate(self.entries[:3]))
        return f"""<section><div class="wrap">
<div class="section-head"><h2>Daily practice</h2><a href="{self.u("practice/")}">Open the practice →</a></div>
<p class="lead reveal">One CyLab challenge, one PortSwigger lab and one CVE proof of concept a day, each with a writeup.</p>
<div class="stats reveal" style="margin-top:1.8rem">
<div class="stat"><b data-count="{self.streak()}">{self.streak()}</b><span>day streak</span></div>
<div class="stat"><b data-count="{self.full_days()}">{self.full_days()}</b><span>full days</span></div>
<div class="stat"><b data-count="{len(self.entries)}">{len(self.entries)}</b><span>writeups</span></div></div>
<div class="heat-wrap reveal" style="margin-top:1.6rem">{self.heatmap(30)}</div>{self.LEGEND}
<ul class="cards" style="margin-top:1.6rem">{latest}</ul></div></section>"""

    def practice_index(self):
        topics = {}
        for e in self.entries:
            if e["topic"]:
                topics[e["topic"]] = topics.get(e["topic"], 0) + 1
        top = sorted(topics.items(), key=lambda kv: (-kv[1], kv[0]))[:8]
        biggest = top[0][1] if top else 1
        bars = "".join(f'<li><span class="label">{esc(n)}</span><span class="track"><span class="fill" style="--w:{round(100 * c / biggest)};--i:{i}"></span></span><span class="n">{c}</span></li>'
                       for i, (n, c) in enumerate(top))
        by_piece = "".join(f'<div class="stat"><b data-count="{sum(1 for e in self.entries if e["piece"] == k)}">{sum(1 for e in self.entries if e["piece"] == k)}</b><span>{v}</span></div>' for k, v in LABELS.items())
        latest = "".join(self.card(self.u(e["path"]), LABELS[e["piece"]], e["title"], e["summary"], when=f"{e['date']:%d %b %Y}", delay=n % 3)
                         for n, e in enumerate(self.entries[:6]))
        repo = self.repo_url()
        body = f"""<div class="wrap page-title"><p class="eyebrow">Practice</p><h1>Daily security practice</h1>
<p class="lead">Every day: one CyLab challenge, one PortSwigger Web Security Academy lab, and a proof of concept for a known, patched CVE. Flags are redacted, and every exploit runs against a vulnerable copy on my own machine.</p></div>
<section><div class="wrap">
<div class="stats reveal"><div class="stat"><b data-count="{self.streak()}">{self.streak()}</b><span>day streak</span></div>
<div class="stat"><b data-count="{self.full_days()}">{self.full_days()}</b><span>full days</span></div>{by_piece}</div>
<div class="section-head" style="margin-top:3rem"><h2>Last year</h2></div>
<div class="heat-wrap">{self.heatmap(53)}</div>{self.LEGEND}</div></section>
{f'<section><div class="wrap"><div class="section-head"><h2>Topics</h2></div><ul class="bars" style="max-width:38rem">{bars}</ul></div></section>' if bars else ""}
<section><div class="wrap"><div class="section-head"><h2>Latest</h2><a href="{self.u("practice/archive/")}">Everything, by day →</a></div><ul class="cards">{latest}</ul>
<p class="muted" style="margin-top:2.5rem">{f'The raw writeups and scripts live in <a href="{esc(repo)}">the repository</a>. ' if repo else ""}The tool I use to keep track of all this is <a href="{self.u("projects/secdesk/")}">secdesk</a>.</p></div></section>"""
        self.write("practice/index.html", self.layout("Daily security practice", body, "practice/",
                   "One CyLab challenge, one PortSwigger lab and one CVE proof of concept a day, with writeups."))

    def practice_archive(self):
        chips = '<button aria-pressed="true" data-piece="all">All</button>' + "".join(
            f'<button aria-pressed="false" data-piece="{k}">{v}</button>' for k, v in LABELS.items())
        groups, current, rows = [], None, ""
        for e in self.entries:
            month = f"{e['date']:%B %Y}"
            if month != current:
                if current:
                    groups.append(f'<h2 class="month">{current}</h2><ul class="list">{rows}</ul>')
                current, rows = month, ""
            rows += (f'<li data-piece="{e["piece"]}"><a href="{self.u(e["path"])}"><time>{e["date"]}</time>'
                     f'<span class="piece">{LABELS[e["piece"]]}</span><span>{esc(e["title"])}</span></a></li>')
        if current:
            groups.append(f'<h2 class="month">{current}</h2><ul class="list">{rows}</ul>')
        body = (f'<div class="wrap page-title"><p class="eyebrow"><a href="{self.u("practice/")}" style="color:inherit;text-decoration:none">Practice</a> / Archive</p>'
                f'<h1>Everything, by day</h1></div><section><div class="wrap"><div class="filters" role="group" aria-label="Filter by type">{chips}</div>{"".join(groups)}</div></section>')
        self.write("practice/archive/index.html", self.layout("Archive", body, "practice/archive/"))

    def repo_url(self):
        gh = self.cfg["github"].rstrip("/")
        return f"{gh}/daily-security" if gh else ""

    def article(self, kicker_html, title, byline, body_html, extra_html, path, description, crumbs, pager=""):
        body_html = body_html.replace('href="/', f'href="{self.base}/')
        body = f"""<article class="article narrow"><header><div class="crumbs">{crumbs}</div><h1>{esc(title)}</h1>
<div class="byline">{byline}</div></header><div class="prose">{body_html}</div>{extra_html}{pager}</article>"""
        self.write(f"{path}index.html", self.layout(title, body, path, description, kind="article"))

    def practice_entries(self):
        for n, e in enumerate(self.entries):
            dest = self.out / e["path"]
            files = []
            for f in sorted(e["folder"].rglob("*")):
                if f.is_file() and f.suffix.lower() in IMAGES | TEXT_FILES and f.name != "README.md":
                    rel = f.relative_to(e["folder"])
                    (dest / rel).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(f, dest / rel)
                    if f.suffix.lower() in TEXT_FILES:
                        files.append(rel.as_posix())
            files_html = ""
            if files:
                files_html = '<h2 style="margin-top:2.6rem;font-size:1.2rem">Files</h2><div class="files">' + "".join(f'<a href="{esc(f)}">{esc(f)}</a>' for f in files) + "</div>"
            words = len(re.findall(r"\w+", e["text"]))
            byline = f'<span>{e["date"]:%d %B %Y}</span><span>{LABELS[e["piece"]]}</span><span>{max(1, round(words / 220))} min read</span>'
            repo = self.repo_url()
            if repo:
                byline += f'<a href="{esc(repo)}/tree/HEAD/entries/{e["date"]}/{e["piece"]}">source</a>'
            older = self.entries[n + 1] if n + 1 < len(self.entries) else None
            newer = self.entries[n - 1] if n > 0 else None
            pager = '<nav class="pager" aria-label="More entries">'
            pager += f'<a class="prev" href="{self.u(older["path"])}"><small>← Older</small>{esc(older["title"])}</a>' if older else "<span></span>"
            pager += f'<a class="next" href="{self.u(newer["path"])}"><small>Newer →</small>{esc(newer["title"])}</a>' if newer else ""
            pager += "</nav>"
            crumbs = f'<a href="{self.u("practice/")}">Practice</a> / <a href="{self.u("practice/archive/")}">Archive</a>'
            self.article("", e["title"], byline, md.render(md.strip_title(e["text"])), files_html, e["path"], e["summary"], crumbs, pager)

    def projects_pages(self):
        cards = "".join(self.card(self.u(x["path"]), "Project", x["title"], x["summary"], x["tags"], delay=n) for n, x in enumerate(self.projects))
        body = (f'<div class="wrap page-title"><p class="eyebrow">Projects</p><h1>Things I\'ve built</h1></div>'
                f'<section><div class="wrap"><ul class="cards">{cards or "<li class=muted>Nothing here yet.</li>"}</ul></div></section>')
        self.write("projects/index.html", self.layout("Projects", body, "projects/", "Tools and projects."))
        for x in self.projects:
            dest = self.out / x["path"]
            dest.mkdir(parents=True, exist_ok=True)
            for img in (ROOT / "content" / "projects").glob("*"):
                if img.suffix.lower() in IMAGES:
                    shutil.copyfile(img, dest / img.name)
            buttons = ""
            if x["repo"]:
                buttons += f'<a class="btn primary" href="{esc(x["repo"])}" rel="noopener">View the source {ICONS["arrow"]}</a>'
            if x["link"]:
                internal = x["link"].startswith("/")
                href = self.base + x["link"] if internal else x["link"]
                buttons += f'<a class="btn" href="{esc(href)}">{"Open the section" if internal else "Visit"}</a>'
            tags = "".join(f'<span class="tag">{esc(t)}</span>' for t in x["tags"])
            extra = f'<div class="cta" style="margin-top:2.5rem">{buttons}</div>' if buttons else ""
            crumbs = f'<a href="{self.u("projects/")}">Projects</a>'
            self.article("", x["title"], tags, md.render(md.strip_title(x["body"])), extra, x["path"], x["summary"], crumbs)

    def blog_pages(self):
        if not self.posts:
            return
        cards = "".join(self.card(self.u(x["path"]), "Post", x["title"], x["summary"], when=f"{x['date']:%d %b %Y}" if x["date"] else "", delay=n % 3)
                        for n, x in enumerate(self.posts))
        body = f'<div class="wrap page-title"><p class="eyebrow">Blog</p><h1>Writing</h1></div><section><div class="wrap"><ul class="cards">{cards}</ul></div></section>'
        self.write("blog/index.html", self.layout("Blog", body, "blog/"))
        for x in self.posts:
            dest = self.out / x["path"]
            dest.mkdir(parents=True, exist_ok=True)
            for img in (ROOT / "content" / "posts").glob("*"):
                if img.suffix.lower() in IMAGES:
                    shutil.copyfile(img, dest / img.name)
            words = len(re.findall(r"\w+", x["body"]))
            byline = (f'<span>{x["date"]:%d %B %Y}</span>' if x["date"] else "") + f'<span>{max(1, round(words / 220))} min read</span>'
            self.article("", x["title"], byline, md.render(md.strip_title(x["body"])), "", x["path"], x["summary"], f'<a href="{self.u("blog/")}">Blog</a>')

    def extras(self):
        shutil.copyfile(ROOT / "static" / "style.css", self.out / "style.css")
        shutil.copyfile(ROOT / "static" / "site.js", self.out / "site.js")
        shutil.copyfile(ROOT / "static" / "favicon.svg", self.out / "favicon.svg")
        self.write(".nojekyll", "")
        self.write("404.html", self.layout("Not found", f'<div class="wrap page-title"><h1>Not found</h1><p class="lead">That page isn\'t here. <a href="{self.u()}">Back to the start.</a></p></div>', "404.html"))
        url = self.cfg["url"].rstrip("/")
        if url:
            pages = ["", "projects/"] + (["practice/", "practice/archive/"] if self.entries else []) + (["blog/"] if self.posts else [])
            pages += [e["path"] for e in self.entries] + [x["path"] for x in self.projects + self.posts]
            urls = "".join(f"<url><loc>{esc(url + '/' + p)}</loc></url>" for p in pages)
            self.write("sitemap.xml", f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>')
            self.write("robots.txt", f"User-agent: *\nAllow: /\nSitemap: {url}/sitemap.xml\n")

    def build(self):
        if self.out.exists():
            shutil.rmtree(self.out)
        self.out.mkdir(parents=True)
        self.extras()
        self.home()
        if self.entries:
            self.practice_index()
            self.practice_archive()
            self.practice_entries()
        self.projects_pages()
        self.blog_pages()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--practice", type=Path, help="path to the daily-security checkout")
    parser.add_argument("--profile", type=Path, help="use this profile.json instead (for previews)")
    parser.add_argument("--base", default="", help="path the site is served under, like /name")
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    parser.add_argument("--serve", action="store_true")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout.reconfigure(errors="replace")

    site = Site("" if args.serve else args.base, args.out, find_practice(args.practice))
    if args.profile:
        site.profile = json.loads(args.profile.read_text(encoding="utf-8"))
    problems = site.collect_practice()
    site.collect_content()
    if problems:
        print("Not building. A finished entry would publish something it shouldn't:")
        sys.exit("\n".join(f"  {p}" for p in problems))
    site.build()

    print(f"Built into {args.out}: {len(site.entries)} writeups, {len(site.projects)} projects, {len(site.posts)} posts")
    if site.skipped:
        print("Left out, not finished: " + ", ".join(site.skipped))
    if args.serve:
        handler = partial(SimpleHTTPRequestHandler, directory=str(args.out))
        print(f"Preview at http://127.0.0.1:{args.port}, Ctrl+C to stop")
        try:
            ThreadingHTTPServer(("127.0.0.1", args.port), handler).serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
