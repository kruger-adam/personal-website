---
name: publish-session
description: Publish a Claude Code session as a page in the "Claude Sessions" section of Adam's site (adamkruger.vercel.app/sessions/), like a blog post - prompts and Claude's replies only, checked for sensitive information first. Use when Adam says "publish this session", "add this to my site", "post this chat to my sessions page", "share this session publicly", or "/publish-session", for the current session or a past one.
---

# Publish a session to adamkruger.vercel.app/sessions/

Repo: github.com/kruger-adam/personal-website (public). Vercel deploys every push to `main` to production, so a push to main = public. Tooling: `uv run tools/sessions.py {recent,add,check,build}` from the repo root (see its docstring). If `uv` is missing: `pip install markdown-it-py` and use `python3 tools/sessions.py`.

Where this runs:
- **A computer** (work Mac, personal laptop): the repo is cloned at `~/personal-website` and this skill is linked into `~/.claude/skills/` (see `tools/README.md`).
- **A cloud session** (Claude mobile app or claude.ai/code) started on this repo: the repo is the working directory; this skill loads from the repo.

Everything Claude writes in the session being published becomes page content. While working on it, describe sensitive findings in general terms in chat; don't name them.

## Steps

1. **Get up to date.** `git checkout main && git pull`.
2. **Find the session file.** Current session: the newest `*.jsonl` under `~/.claude/projects/` whose name matches this session's ID (or the newest one in the folder for the current working directory). Past session, or one from Cowork or the desktop app's Code tab: `uv run tools/sessions.py recent -n 20` and ask Adam which one if it isn't obvious. Copy it to a temp folder first (it keeps growing).
3. **Extract.** `uv run tools/sessions.py add <copy.jsonl> [--slug short-slug]`. Re-running on the same session refreshes the turns and keeps the metadata. To stop the page early (e.g. before the "go ahead, publish" exchange), set `"end_after_prompt": N` in the data file.
   **Updating an already-published session** (Adam runs the command again in it): same steps, same URL. If the data file has `end_after_prompt`, the refresh adds nothing until it changes: ask Adam where the page should end now (default: through the latest exchange, minus any "go ahead, publish" back-and-forth). Steps 4-5 then only need the new turns, plus a check that the summary and topics still fit.
4. **Pattern check.** `uv run tools/sessions.py check <slug>`. Optional private watchlist of names/terms (one per line): `~/.config/claude-sessions/watchlist.txt` (never in the repo).
5. **Read every turn yourself** (the cleaned text in `sessions/data/<slug>.json`). Flag, don't decide: other people's names or descriptions of them, anything about job candidates or hiring, compensation, an employer's internal opinions, plans, tools, IDs or channel names, private repo names, anything marked confidential, other people's personal details, credentials. If `~/.claude/CLAUDE.md` exists, apply its confidentiality rules too. Pattern checks miss names, so this step is required.
6. **Propose fixes and metadata.** Fixes go in the data file's `redactions` list (`{"find": "...", "replace": "[removed]"}`), so the page shows a marker. Data files are public, so apply fixes before any commit. Propose a title, 3-5 topics (reuse topics already used in `sessions/data/*.json`) and a 1-2 sentence summary (it's labeled "written by Claude"). Leave `note` empty for Adam unless he dictates one.
7. **Preview.** On a computer: `uv run tools/sessions.py build --drafts`, serve with `python3 -m http.server 8765 --bind 127.0.0.1` from the repo root, and open `http://127.0.0.1:8765/sessions/<slug>/`. In a cloud session: give Adam the title, summary, topics, check results and anything flagged in chat. Adam reads it.
8. **Publish only on Adam's explicit OK.** Set `"status": "published"`, run `uv run tools/sessions.py build` (without `--drafts`: this also refreshes sitemap.xml), and commit as the repo's existing author (`git log -1 --format='%an <%ae>'`; if no git identity is set, pass it with `git -c user.name=... -c user.email=...`), never a work address. Push to `main`. After it deploys (~1 min), check `https://adamkruger.vercel.app/sessions/<slug>/` returns 200 and give him the URL.

## Notes
- Dropped automatically: tool calls and output, thinking, system reminders, helper-agent runs, local file paths (shown as "[local path]").
- The session file sometimes omits short progress messages Claude writes between tool calls; final replies are always saved. To get an answer onto the page from the session being published, give it as the final reply of a turn and do the last refresh and push on the next turn.
- Sources: terminal sessions, the desktop app's Code tab and Cowork are saved on the computer they ran on (Cowork under `~/Library/Application Support/Claude/local-agent-mode-sessions/`); `recent` lists all three. Cloud sessions (mobile app, claude.ai/code) are saved inside the cloud session. Chat conversations aren't saved anywhere this tool can read.
