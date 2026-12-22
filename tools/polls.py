#!/usr/bin/env python3
"""Review polls sent in through /polls/.

    python3 tools/polls.py list
    python3 tools/polls.py remove POST_ID [POST_ID ...]

Needs the Vercel CLI, logged in, with this folder linked (`vercel link`).
To accept one: confirm its total on X, add it to polls/polls.json, push,
then remove it from the queue here. To reject one, just remove it.
"""
import json
import pathlib
import subprocess
import sys
import tempfile
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
PENDING = "bigpolls:pending"


def credentials():
    with tempfile.TemporaryDirectory() as tmp:
        env_file = pathlib.Path(tmp) / "env"
        subprocess.run(
            ["vercel", "env", "pull", str(env_file), "--environment=development", "--yes"],
            cwd=ROOT, check=True, capture_output=True,
        )
        env = dict(
            line.split("=", 1) for line in env_file.read_text().splitlines()
            if "=" in line and not line.startswith("#")
        )
    return env["KV_REST_API_URL"].strip('"'), env["KV_REST_API_TOKEN"].strip('"')


def redis(url, token, *command):
    request = urllib.request.Request(
        url, data=json.dumps(command).encode(),
        headers={"Authorization": f"Bearer {token}"},
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.load(response)["result"]


def main():
    args = sys.argv[1:]
    if args[:1] == ["list"]:
        url, token = credentials()
        flat = redis(url, token, "HGETALL", PENDING)
        entries = [(post_id, json.loads(raw)) for post_id, raw in zip(flat[::2], flat[1::2])]
        if not entries:
            print("Nothing waiting.")
        for post_id, e in sorted(entries, key=lambda item: -item[1]["votes"]):
            print(f'{post_id}  {e["votes"]:>12,}  {e["submittedAt"][:10]}  {e["url"]}')
    elif args[:1] == ["remove"] and len(args) > 1:
        url, token = credentials()
        print(f'Removed {redis(url, token, "HDEL", PENDING, *args[1:])}.')
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
