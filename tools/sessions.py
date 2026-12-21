# /// script
# requires-python = ">=3.10"
# dependencies = ["markdown-it-py>=3"]
# ///
"""Publish selected Claude Code sessions as pages on this site.

    uv run tools/sessions.py recent [-n 15]                     # list recent sessions (terminal, desktop Code tab, Cowork)
    uv run tools/sessions.py add SESSION.jsonl [--slug SLUG]   # extract or refresh a session (as a draft)
    uv run tools/sessions.py check SLUG                         # list anything that looks sensitive
    uv run tools/sessions.py build [--drafts]                   # write sessions/ pages, search data, sitemap

Data files are public (they're in the repo), so they only ever hold cleaned text: local paths and
"redactions" are applied when a session is added and again at build. "end_after_prompt": N stops
the page after Claude's reply to prompt N.

What gets published: your prompts and Claude's written replies. Tool calls, their raw
output, thinking, system reminders and helper-agent runs are dropped; where Claude used
tools, a one-line note says what kind ("2 web searches"). Each session's data file in
sessions/data/ holds editable metadata (title, summary, topics, note, redactions, status).
Only sessions with "status": "published" are built, unless you pass --drafts.
"""
import argparse
import collections
import datetime as dt
import html
import json
import re
import sys
from pathlib import Path

from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "sessions" / "data"
OUT = ROOT / "sessions"
SITE = "https://adamkruger.vercel.app"
AUTHOR = "Adam"
SOURCES = {"cli": "Terminal", "sdk-cli": "Terminal (scripted)", "claude-desktop": "Desktop Code tab",
           "local-agent": "Cowork"}
SESSION_DIRS = [Path.home() / ".claude" / "projects",
                Path.home() / "Library" / "Application Support" / "Claude" / "local-agent-mode-sessions"]
WATCHLIST = Path.home() / ".config" / "claude-sessions" / "watchlist.txt"  # private, never in the repo

FRIENDLY = {
    "WebSearch": ("web search", "web searches"),
    "WebFetch": ("page read", "pages read"),
    "Agent": ("helper agent", "helper agents"),
    "Bash": ("terminal command", "terminal commands"),
    "Read": ("file read", "files read"),
    "Write": ("file written", "files written"),
    "Edit": ("file edit", "file edits"),
    "Grep": ("search", "searches"),
    "Glob": ("file lookup", "file lookups"),
}
EFFORT_ORDER = ["low", "medium", "high", "xhigh", "max"]
EFFORT_LABEL = {"low": "Low", "medium": "Medium", "high": "High", "xhigh": "Extra high", "max": "Max"}
# Slash commands that change settings or show info without Claude replying: left off the page.
HOUSEKEEPING = {"/model", "/effort", "/compact", "/context", "/cost", "/usage", "/clear", "/config", "/status",
                "/help", "/fast", "/login", "/logout", "/permissions", "/memory", "/resume", "/rename", "/theme",
                "/vim", "/exit", "/doctor", "/mcp", "/hooks", "/agents", "/add-dir", "/export", "/copy", "/plugin",
                "/ide", "/terminal-setup", "/statusline", "/privacy-settings", "/release-notes", "/upgrade",
                "/output-style", "/todos", "/tasks"}
SKIP_TOOLS = {"ToolSearch", "TodoWrite", "TaskOutput"}
REMINDER = re.compile(r"<system-reminder>.*?</system-reminder>", re.S)
LOCAL_PATH = re.compile(r"(?<![\w/])(?:~|/Users/[\w.-]+|/private/tmp|/tmp|/var/folders)(?:/[\w.@+-]+)+/?")
NOISE_PREFIXES = ("<command-", "<local-command", "Caveat: The messages below", "[Request interrupted")

FLAGS = {
    "email address": re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"),
    "local path": LOCAL_PATH,
    "Slack-style ID": re.compile(r"\b[CUGDW][A-Z0-9]{8,11}\b"),
    "phone number": re.compile(r"\+?\d[\d ().-]{8,}\d"),
    "long ID or key": re.compile(r"\b(?=[A-Za-z0-9_-]*\d)[A-Za-z0-9_-]{24,}\b"),
    "dollar amount": re.compile(r"\$\s?\d[\d,.]*\s?[kKmM]?"),
}

md = MarkdownIt("commonmark", {"html": False, "linkify": False}).enable("table")


# ---------- recent ----------

def peek(path):
    title, first_prompt, entry, ts = None, None, None, None
    with open(path, encoding="utf-8", errors="ignore") as fh:
        for line in fh:
            if '"ai-title"' not in line and '"entrypoint"' not in line and '"type":"user"' not in line:
                continue
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                continue
            entry = entry or d.get("entrypoint")
            if d.get("type") == "ai-title":
                title = d.get("aiTitle") or title
            if d.get("type") == "user" and not first_prompt and not d.get("isMeta"):
                first_prompt = user_text((d.get("message") or {}).get("content")) or None
                ts = ts or d.get("timestamp")
    return title, first_prompt, entry, ts


def cmd_recent(args):
    files = [f for d in SESSION_DIRS if d.exists() for f in d.rglob("*.jsonl") if "subagents" not in f.parts]
    files.sort(key=lambda f: f.stat().st_mtime, reverse=True)
    shown = 0
    for f in files:
        if shown >= args.n:
            break
        title, prompt, entry, ts = peek(f)
        if not prompt:
            continue
        shown += 1
        when = dt.datetime.fromtimestamp(f.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
        label = title or prompt[:70].replace("\n", " ")
        print(f"{shown:>2}. {when}  [{SOURCES.get(entry, entry or '?')}]  {label}\n    {f}")


# ---------- add ----------

def model_name(model_id):
    if not model_id or not model_id.startswith("claude"):
        return "Claude"
    parts = [p for p in model_id.split("-")[1:] if not re.fullmatch(r"\d{8}", p)]
    words = [p for p in parts if not p.isdigit()]
    nums = [p for p in parts if p.isdigit()]
    return "Claude " + " ".join(w.capitalize() for w in words) + (" " + ".".join(nums) if nums else "")


def friendly_tool(name):
    if name.startswith("mcp__"):
        return ("connector call", "connector calls")
    return FRIENDLY.get(name, ("tool call", "tool calls"))


def command_text(content):
    """'/name args' for a slash command the user typed, else ''."""
    text = content if isinstance(content, str) else ""
    m = re.search(r"<command-name>(.*?)</command-name>", text, re.S)
    if not text.startswith("<command-") or not m:
        return ""
    args = re.search(r"<command-args>(.*?)</command-args>", text, re.S)
    name = m.group(1).strip()
    name = name if name.startswith("/") else "/" + name
    return (name + " " + (args.group(1).strip() if args else "")).strip()


def user_text(content):
    if isinstance(content, str):
        pieces = [content]
    elif isinstance(content, list):
        if any(b.get("type") == "tool_result" for b in content):
            return ""
        pieces = [b.get("text", "") if b.get("type") == "text" else "[image]" if b.get("type") == "image" else ""
                  for b in content]
    else:
        return ""
    text = REMINDER.sub("", "\n".join(pieces)).strip()
    if not text or text.startswith(NOISE_PREFIXES):
        return ""
    return text


def local_date(ts):
    return dt.datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone().date().isoformat() if ts else ""


def extract(jsonl_path):
    rows = []
    for line in open(jsonl_path, encoding="utf-8"):
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    title, session_id, model, first_ts = None, None, None, None
    turns, pending_tools, efforts = [], collections.Counter(), set()
    for d in rows:
        session_id = session_id or d.get("sessionId")
        if d.get("type") == "ai-title":
            title = d.get("aiTitle") or title
        if d.get("isSidechain") or d.get("isMeta") or d.get("isApiErrorMessage") or d.get("isCompactSummary"):
            continue
        msg = d.get("message") or {}
        if d.get("type") == "user":
            command = command_text(msg.get("content"))
            if command and command.split()[0] in HOUSEKEEPING:
                continue
            text = command or user_text(msg.get("content"))
            if text:
                first_ts = first_ts or d.get("timestamp")
                turn = {"role": "user", "text": text, "date": local_date(d.get("timestamp"))}
                if command:
                    turn["command"] = True
                turns.append(turn)
                pending_tools = collections.Counter()
        elif d.get("type") == "assistant" and isinstance(msg.get("content"), list):
            model = msg.get("model") or model
            if d.get("effort") or d.get("perTurnEffort"):
                efforts.add(d.get("effort") or d.get("perTurnEffort"))
            for b in msg["content"]:
                if b.get("type") == "tool_use" and b.get("name") not in SKIP_TOOLS:
                    pending_tools[b["name"]] += 1
                elif b.get("type") == "text" and b.get("text", "").strip() not in ("", "(no content)"):
                    if not turns or turns[-1]["role"] != "claude":
                        turns.append({"role": "claude", "parts": []})
                    if pending_tools:
                        turns[-1]["parts"].append({"type": "tools", "tools": dict(pending_tools)})
                        pending_tools = collections.Counter()
                    turns[-1]["parts"].append({"type": "text", "text": b["text"].strip()})
    date = local_date(first_ts)
    effort = sorted(efforts, key=lambda e: EFFORT_ORDER.index(e) if e in EFFORT_ORDER else 99)
    return {"title": title, "session_id": session_id, "model": model_name(model), "effort": effort,
            "date": date, "turns": turns}


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", (text or "session").lower()).strip("-")[:60]


def cmd_add(args):
    ex = extract(args.jsonl)
    existing = None
    for f in DATA.glob("*.json"):
        d = json.loads(f.read_text())
        if ex["session_id"] and d.get("session_id") == ex["session_id"]:
            existing = (f, d)
    if existing:
        path, data = existing
        data.update({"turns": ex["turns"], "model": ex["model"], "effort": ex["effort"]})
        print(f"refreshed {path.relative_to(ROOT)} ({len(ex['turns'])} turns); metadata kept")
    else:
        slug = args.slug or slugify(ex["title"])
        path = DATA / f"{slug}.json"
        data = {
            "slug": slug,
            "status": "draft",
            "title": ex["title"] or "Untitled session",
            "date": ex["date"],
            "model": ex["model"],
            "effort": ex["effort"],
            "topics": [],
            "summary": "",
            "note": "",
            "redactions": [],
            "end_after_prompt": None,
            "session_id": ex["session_id"],
            "turns": ex["turns"],
        }
        print(f"added {path.relative_to(ROOT)} as a draft ({len(ex['turns'])} turns)")
    DATA.mkdir(parents=True, exist_ok=True)
    normalize(data)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


# ---------- shared ----------

def load_all(include_drafts):
    items = []
    for f in sorted(DATA.glob("*.json")):
        d = json.loads(f.read_text())
        if d.get("status") == "published" or include_drafts:
            items.append(d)
    return sorted(items, key=lambda d: (d.get("date", ""), d.get("title", "")), reverse=True)


def clean(text, data):
    for r in data.get("redactions", []):
        text = text.replace(r["find"], r.get("replace", "[removed]"))
    return LOCAL_PATH.sub("[local path]", text)


def normalize(data):
    """Trim to end_after_prompt and store only cleaned text: data files are public too."""
    n = data.get("end_after_prompt")
    if n:
        kept, seen = [], 0
        for t in data["turns"]:
            if t["role"] == "user":
                seen += 1
                if seen > n:
                    break
            kept.append(t)
        data["turns"] = kept
    dates = [t["date"] for t in data["turns"] if t["role"] == "user" and t.get("date")]
    data["updated"] = max(dates) if dates else data.get("date", "")
    for t in data["turns"]:
        if t["role"] == "user":
            t["text"] = clean(t["text"], data)
        else:
            for part in t["parts"]:
                if part["type"] == "text":
                    part["text"] = clean(part["text"], data)
    return data


def save(data):
    (DATA / f"{data['slug']}.json").write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def all_text(data):
    out = [data.get("title", ""), data.get("summary", ""), data.get("note", "")]
    for t in data["turns"]:
        if t["role"] == "user":
            out.append(clean(t["text"], data))
        else:
            out += [clean(p["text"], data) for p in t["parts"] if p["type"] == "text"]
    return "\n".join(out)


# ---------- check ----------

def cmd_check(args):
    data = json.loads((DATA / f"{args.slug}.json").read_text())
    text = all_text(data)
    watch = []
    if WATCHLIST.exists():
        watch = [w.strip() for w in WATCHLIST.read_text().splitlines() if w.strip() and not w.startswith("#")]
    found = False
    for label, rx in FLAGS.items():
        hits = sorted(set(m if isinstance(m, str) else m[0] for m in rx.findall(text)))
        if hits:
            found = True
            print(f"{label}: {hits[:15]}")
    for w in watch:
        if w.lower() in text.lower():
            found = True
            print(f"watchlist term: {w}")
    urls = sorted(set(re.findall(r"https?://[^\s)\]>\"']+", text)))
    print(f"\n{len(urls)} links (check none are private):")
    for u in urls:
        print("  " + u)
    if not found:
        print("\nno pattern flags. Still read the whole page before publishing.")


# ---------- build ----------

def tool_note(tools):
    parts = []
    for name, n in tools.items():
        one, many = friendly_tool(name)
        parts.append(f"{n} {one if n == 1 else many}")
    return "Claude used " + ", ".join(parts)


def linkify_escaped(text):
    esc = html.escape(text)
    esc = re.sub(r"(https?://[^\s<]+[^\s<.,;:!?)\]])", r'<a href="\1" rel="noopener">\1</a>', esc)
    return "<p>" + esc.replace("\n\n", "</p><p>").replace("\n", "<br>") + "</p>"


def nav():
    return f"""<header class="header scrolled">
    <nav class="nav">
      <a href="/" class="logo">Adam Kruger</a>
      <button class="nav-toggle" aria-label="Toggle menu"><span></span><span></span><span></span></button>
      <ul class="nav-links">
        <li><a href="/#projects">Work</a></li>
        <li><a href="/#side-projects">Side Projects</a></li>
        <li><a href="/sessions/">Claude Sessions</a></li>
        <li><a href="/#podcast-history">Listening</a></li>
        <li><a href="/#contact">Contact</a></li>
      </ul>
    </nav>
  </header>"""


def head(title, description, url):
    t, d = html.escape(title), html.escape(description)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{t}</title>
  <meta name="description" content="{d}">
  <link rel="canonical" href="{url}">
  <meta property="og:title" content="{t}">
  <meta property="og:description" content="{d}">
  <meta property="og:url" content="{url}">
  <meta property="og:type" content="article">
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=DM+Sans:ital,opsz,wght@0,9..40,400;0,9..40,500;0,9..40,600;0,9..40,700;1,9..40,400&family=Fraunces:ital,opsz,wght@0,9..144,400;0,9..144,600;0,9..144,700;1,9..144,400&display=swap" rel="stylesheet">
  <link rel="stylesheet" href="/styles.css">
  <link rel="stylesheet" href="/sessions/sessions.css">
</head>
<body>"""


def fmt_date(iso):
    try:
        return dt.date.fromisoformat(iso).strftime("%B %-d, %Y")
    except ValueError:
        return iso


def date_span(start, end):
    """'December 21, 2026', 'December 21 to 23, 2026', 'November 30 to December 2, 2026'."""
    if not end or end <= start:
        return fmt_date(start)
    try:
        a, b = dt.date.fromisoformat(start), dt.date.fromisoformat(end)
    except ValueError:
        return f"{start} to {end}"
    if a.year != b.year:
        return f"{fmt_date(start)} to {fmt_date(end)}"
    if a.month != b.month:
        return f"{a.strftime('%B %-d')} to {b.strftime('%B %-d')}, {b.year}"
    return f"{a.strftime('%B %-d')} to {b.day}, {b.year}"


def meta_line(data):
    effort = data.get("effort") or []
    labels = [EFFORT_LABEL.get(e, e) for e in effort]
    parts = [date_span(data["date"], data.get("updated")), html.escape(data["model"])]
    if labels:
        parts.append(html.escape(labels[0] if len(labels) == 1 else f"{labels[0]} to {labels[-1]}") + " effort")
    parts.append(f"{prompt_count(data)} prompts")
    return " · ".join(parts)


def prompt_count(data):
    return sum(1 for t in data["turns"] if t["role"] == "user")


def topic_chips(topics, link=False):
    if link:
        return "".join(f'<a class="topic" href="/sessions/?topic={html.escape(t)}">{html.escape(t)}</a>' for t in topics)
    return "".join(f'<span class="topic">{html.escape(t)}</span>' for t in topics)


def render_session(data):
    url = f"{SITE}/sessions/{data['slug']}/"
    desc = data.get("summary") or f"A conversation with {data['model']}."
    body = [head(f"{data['title']} | Claude Sessions | Adam Kruger", desc, url), nav(), '<main class="session-page">']
    body.append('<a class="back" href="/sessions/">← All Claude sessions</a>')
    body.append(f"<h1>{html.escape(data['title'])}</h1>")
    body.append(f'<p class="session-meta">{meta_line(data)}</p>')
    if data.get("topics"):
        body.append(f'<div class="topics">{topic_chips(data["topics"], link=True)}</div>')
    if data.get("note"):
        body.append(f'<div class="author-note"><div class="label">{AUTHOR}\'s note</div>{linkify_escaped(data["note"])}</div>')
    if data.get("summary"):
        body.append(f'<div class="summary"><div class="label">Summary (written by Claude)</div>'
                    f'<p>{html.escape(data["summary"])}</p></div>')
    body.append('<p class="ai-notice">This is a copy of the conversation from Claude Code\'s session file: my prompts and Claude\'s replies, '
                'unedited except where marked. Tool calls and their raw output are left out.</p>')
    for t in data["turns"]:
        if t["role"] == "user":
            text = (f'<p><code>{html.escape(t["text"])}</code></p>' if t.get("command")
                    else linkify_escaped(clean(t["text"], data)))
            body.append(f'<section class="turn turn-user"><div class="who">{AUTHOR}</div>{text}</section>')
        else:
            inner = []
            for p in t["parts"]:
                if p["type"] == "tools":
                    inner.append(f'<div class="tool-note">{html.escape(tool_note(p["tools"]))}</div>')
                else:
                    inner.append(md.render(clean(p["text"], data)))
            body.append('<section class="turn turn-claude"><div class="who">Claude</div>' + "".join(inner) + "</section>")
    body.append('<a class="back" href="/sessions/">← All Claude sessions</a></main>')
    body.append('<footer class="footer"><p>© 2026 Adam Kruger.</p></footer>')
    body.append('<script src="/script.js"></script></body></html>')
    return "\n".join(body)


def render_index(items):
    url = f"{SITE}/sessions/"
    desc = "Selected conversations with Claude, published like blog posts."
    all_topics = sorted({t for d in items for t in d.get("topics", [])}, key=str.lower)
    body = [head("Claude Sessions | Adam Kruger", desc, url), nav(), '<main class="session-page sessions-index">']
    body.append("<h1>Claude Sessions</h1>")
    body.append('<p class="intro">Selected conversations with Claude, shared like blog posts. Each page shows my prompts '
                "and Claude's replies. Tool calls and their raw output are left out, and every session is checked for "
                "sensitive information before it goes up.</p>")
    chips = "".join('<button class="topic" data-topic="%s">%s</button>' % (html.escape(t), html.escape(t)) for t in all_topics)
    body.append('<div class="controls"><input id="q" type="search" placeholder="Search sessions" aria-label="Search sessions">'
                f'<div class="topics" id="topic-filters">{chips}</div>'
                '<p class="count" id="count"></p></div>')
    body.append('<ol class="session-list" id="list">')
    for d in items:
        draft = ' <span class="draft">draft</span>' if d.get("status") != "published" else ""
        body.append(
            f'<li class="session-card" data-slug="{d["slug"]}" data-topics="{html.escape(json.dumps(d.get("topics", [])))}">'
            f'<a href="/sessions/{d["slug"]}/"><h2>{html.escape(d["title"])}{draft}</h2></a>'
            f'<p class="session-meta">{meta_line(d)}</p>'
            + (f'<p class="summary-line">{html.escape(d["summary"])}</p>' if d.get("summary") else "")
            + f'<div class="topics">{topic_chips(d.get("topics", []))}</div></li>')
    body.append("</ol>")
    if not items:
        body.append('<p class="empty">Nothing published yet.</p>')
    body.append("</main>")
    body.append('<footer class="footer"><p>© 2026 Adam Kruger.</p></footer>')
    body.append('<script src="/script.js"></script><script src="/sessions/sessions.js"></script></body></html>')
    return "\n".join(body)


def write_sitemap(items):
    today = dt.date.today().isoformat()
    urls = [(f"{SITE}/", "monthly", "1.0", today), (f"{SITE}/sessions/", "weekly", "0.8", today)]
    urls += [(f"{SITE}/sessions/{d['slug']}/", "yearly", "0.6", d["date"]) for d in items if d.get("status") == "published"]
    lines = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for loc, freq, pri, mod in urls:
        lines.append(f"  <url>\n    <loc>{loc}</loc>\n    <lastmod>{mod}</lastmod>\n"
                     f"    <changefreq>{freq}</changefreq>\n    <priority>{pri}</priority>\n  </url>")
    lines.append("</urlset>")
    (ROOT / "sitemap.xml").write_text("\n".join(lines) + "\n")


def cmd_build(args):
    items = load_all(args.drafts)
    keep = {d["slug"] for d in items}
    for sub in OUT.iterdir():
        if sub.is_dir() and sub.name != "data" and sub.name not in keep and (sub / "index.html").exists():
            (sub / "index.html").unlink()
            sub.rmdir()
    for d in items:
        save(normalize(d))
        (OUT / d["slug"]).mkdir(exist_ok=True)
        (OUT / d["slug"] / "index.html").write_text(render_session(d))
    (OUT / "index.html").write_text(render_index(items))
    search = [{"slug": d["slug"], "text": all_text(d).lower()} for d in items]
    (OUT / "search.json").write_text(json.dumps(search, ensure_ascii=False))
    if not args.drafts:
        write_sitemap(items)
    print(f"built {len(items)} session page(s){' including drafts' if args.drafts else ''}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("recent"); r.add_argument("-n", type=int, default=15)
    a = sub.add_parser("add"); a.add_argument("jsonl"); a.add_argument("--slug")
    c = sub.add_parser("check"); c.add_argument("slug")
    b = sub.add_parser("build"); b.add_argument("--drafts", action="store_true")
    args = ap.parse_args()
    {"recent": cmd_recent, "add": cmd_add, "check": cmd_check, "build": cmd_build}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
