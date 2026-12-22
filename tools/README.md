# Claude Sessions tooling

`sessions.py` turns a Claude Code session file into a page under `/sessions/`: prompts and Claude's replies only, with tool calls, thinking and local paths removed. The `publish-session` skill in `.claude/skills/` walks Claude through extracting, checking, previewing and publishing a session.

## Set up a computer (once)

```sh
git clone https://github.com/kruger-adam/personal-website.git ~/personal-website
mkdir -p ~/.claude/skills && ln -s ~/personal-website/.claude/skills/publish-session ~/.claude/skills/publish-session
gh auth login   # so pushes to GitHub work
```

Needs `uv` (https://docs.astral.sh/uv/) or `pip install markdown-it-py`. Then in any Claude Code session on that computer, type `/publish-session`.

## Phone or claude.ai/code

Start a cloud Code session on this repo. The skill loads from the repo, so `/publish-session` works there too.

## Poll submissions

Entries sent in through `/polls/` wait in a queue. `python3 tools/polls.py list` shows them; see the top of `polls.py` for accepting and rejecting.
