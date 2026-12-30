"""A small, safe markdown renderer for the site. Standard library only.

Raw HTML in the source is escaped, and links only go to http(s), mailto or
relative addresses.
"""

import html
import re

def safe_url(url):
    """Links to web pages, mail and relative files only, so no javascript: URLs."""
    plain = html.unescape(url).strip()
    if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", plain) and not plain.lower().startswith(("http://", "https://", "mailto:")):
        return None
    return url


def inline(text):
    parts = re.split(r"(`+)(.+?)\1", text)
    out = []
    # re.split with two groups gives: text, ticks, code, text, ticks, code, ...
    for i in range(0, len(parts), 3):
        out.append(inline_plain(parts[i]))
        if i + 2 < len(parts):
            out.append(f"<code>{html.escape(parts[i + 2].strip())}</code>")
    return "".join(out)


def inline_plain(text):
    text = html.escape(text, quote=True)

    def image(m):
        src = safe_url(m[2])
        return f'<img src="{src}" alt="{m[1]}" loading="lazy">' if src else m[0]

    def link(m):
        href = safe_url(m[2])
        if not href:
            return m[1]
        external = href.startswith(("http://", "https://"))
        extra = ' rel="noopener noreferrer"' if external else ""
        return f'<a href="{href}"{extra}>{m[1]}</a>'

    text = re.sub(r'!\[([^\]]*)\]\(([^)\s]+)(?:\s+&quot;[^&]*&quot;)?\)', image, text)
    text = re.sub(r'(?<!!)\[([^\]]+)\]\(([^)\s]+)\)', link, text)
    text = re.sub(r"&lt;(https?://[^\s&]+)&gt;", r'<a href="\1">\1</a>', text)
    # bare web addresses, but not ones already inside an attribute or a link
    def bare(m):
        url = m[0].rstrip(".,;:!?")
        return f'<a href="{url}" rel="noopener noreferrer">{url}</a>' + m[0][len(url):]
    text = re.sub(r'(?<![">=/\w])https?://[^\s<]+', bare, text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", text)
    text = re.sub(r"(?<!\w)_(?!\s)(.+?)(?<!\s)_(?!\w)", r"<em>\1</em>", text)
    return text


BLOCK_START = re.compile(r"^(#{1,6}\s|```|~~~|>|\s*[-*+]\s|\s*\d+[.)]\s|-{3,}$|\*{3,}$)")
LIST_ITEM = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$")


def render(text):
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    return "\n".join(blocks(text.replace("\r\n", "\n").split("\n")))


def blocks(lines):
    out = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue

        fence = re.match(r"^(```|~~~)\s*([\w+-]*)", line)
        if fence:
            body = []
            i += 1
            while i < len(lines) and not lines[i].startswith(fence[1]):
                body.append(lines[i])
                i += 1
            i += 1
            lang = f' class="language-{fence[2]}"' if fence[2] else ""
            out.append(f"<pre><code{lang}>{html.escape(chr(10).join(body))}</code></pre>")
            continue

        heading = re.match(r"^(#{1,6})\s+(.*?)\s*#*$", line)
        if heading:
            level = len(heading[1])
            slug = re.sub(r"[^a-z0-9]+", "-", heading[2].lower()).strip("-")
            out.append(f'<h{level} id="{slug}">{inline(heading[2])}</h{level}>')
            i += 1
            continue

        if re.match(r"^(-{3,}|\*{3,})$", line.strip()):
            out.append("<hr>")
            i += 1
            continue

        if line.startswith(">"):
            quoted = []
            while i < len(lines) and lines[i].startswith(">"):
                quoted.append(re.sub(r"^>\s?", "", lines[i]))
                i += 1
            out.append("<blockquote>" + "\n".join(blocks(quoted)) + "</blockquote>")
            continue

        if "|" in line and i + 1 < len(lines) and re.match(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$", lines[i + 1]):
            def cells(row):
                return [c.strip() for c in row.strip().strip("|").split("|")]
            head = cells(line)
            i += 2
            rows = []
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                rows.append(cells(lines[i]))
                i += 1
            table = "<table><thead><tr>" + "".join(f"<th>{inline(c)}</th>" for c in head) + "</tr></thead><tbody>"
            for row in rows:
                table += "<tr>" + "".join(f"<td>{inline(c)}</td>" for c in row) + "</tr>"
            out.append(table + "</tbody></table>")
            continue

        if LIST_ITEM.match(line):
            html_list, i = parse_list(lines, i)
            out.append(html_list)
            continue

        paragraph = [line.strip()]
        i += 1
        while i < len(lines) and lines[i].strip() and not BLOCK_START.match(lines[i]):
            paragraph.append(lines[i].strip())
            i += 1
        out.append(f"<p>{inline(' '.join(paragraph))}</p>")
    return out


def parse_list(lines, i):
    first = LIST_ITEM.match(lines[i])
    indent = len(first[1])
    tag = "ol" if first[2][0].isdigit() else "ul"
    items = []
    while i < len(lines):
        match = LIST_ITEM.match(lines[i])
        if not match or len(match[1]) < indent:
            break
        if len(match[1]) > indent:  # a nested list belongs to the item before it
            nested, i = parse_list(lines, i)
            if items:
                items[-1] += nested
            continue
        item = match[3]
        i += 1
        # wrapped continuation lines of the same item
        while i < len(lines) and lines[i].strip() and not LIST_ITEM.match(lines[i]) and not BLOCK_START.match(lines[i]) and lines[i].startswith(" "):
            item += " " + lines[i].strip()
            i += 1
        items.append(inline(item))
    return f"<{tag}>" + "".join(f"<li>{item}</li>" for item in items) + f"</{tag}>", i


def front_matter(text):
    """Split a leading ---/--- block of `key: value` lines from the body."""
    match = re.match(r"^---\s*\n(.*?)\n---\s*\n?", text, re.S)
    if not match:
        return {}, text
    meta = {}
    for line in match[1].splitlines():
        key, sep, value = line.partition(":")
        if sep:
            meta[key.strip()] = value.strip().strip("\"'")
    return meta, text[match.end():]


def first_heading(text, fallback=""):
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return fallback


def first_paragraph(text):
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    for chunk in re.split(r"\n\s*\n", text):
        chunk = chunk.strip()
        if chunk and not chunk.startswith(("#", "!", "```", "|", "-", ">")):
            return re.sub(r"[*`_]|\[([^\]]+)\]\([^)]*\)", lambda m: m[1] or "", " ".join(chunk.split()))
    return ""


def strip_title(text):
    """Drop the first '# ' line, for pages that print their own title."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("# "):
            return "\n".join(lines[:i] + lines[i + 1:]).lstrip("\n")
    return text
