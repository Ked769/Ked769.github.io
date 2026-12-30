# Kedar Sivaramakrishnan

Source of my personal site: who I am, what I build, and the daily security practice.

A small Python script (`build.py`, standard library only) turns this repo and my
[daily-security](https://github.com/Ked769/daily-security) writeups into static files.
No framework, no trackers, no cookies, no requests to other sites.

```sh
python build.py --serve       # build and preview at http://127.0.0.1:8000
python build.py               # build into dist/
```

`build.py` finds daily-security in `../daily-security` or `~/daily-security`; use
`--practice PATH` for anywhere else.

## Where things go

| File | What it holds |
|---|---|
| `profile.json` | About, headline, experience, education, skills. Anything left blank is left off the page. |
| `site.json` | Site title, links, and the public address (needed for the sitemap). |
| `content/projects/*.md` | One project each: front matter (`title`, `summary`, `repo`, `tags`, `order`), then markdown. |
| `content/posts/*.md` | Blog posts (`title`, `date`, `summary`). The Blog link appears with the first one. |
| `static/` | Stylesheet, script, favicon. |

The Practice section is built from finished entries in daily-security. An entry
that still has `FILL ME IN` is left out, and one with a flag, a lab address or a
key makes the build fail instead of publishing it. Screenshots can't be checked.

## Hosting

`.github/workflows/pages.yml` publishes to GitHub Pages on every push and once a day, at https://ked769.github.io. To use my own domain later, set it under Settings > Pages, add a `CNAME` file in `static/`, and update `url` in `site.json`.
