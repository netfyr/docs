#!/usr/bin/env python3
"""Choose a core-update branch unless an existing PR blocks the proposal."""

import argparse
import json
import os
import re
import subprocess
import sys

from sync_core import revision


def branch_for_update(core, base, pull_requests, app_bot_id=""):
    bots = {41898282}  # github-actions[bot]
    if app_bot_id:
        if not re.fullmatch(r"[1-9][0-9]*", app_bot_id):
            raise ValueError("DOCS_SYNC_BOT_ID must be a positive numeric user ID")
        bots.add(int(app_bot_id))
    for pull_request in pull_requests:
        head, target = pull_request["head"], pull_request["base"]
        user = pull_request.get("user") or {}
        if ((head.get("repo") or {}).get("full_name") != "netfyr/docs"
                or target["repo"]["full_name"] != "netfyr/docs" or target["ref"] != "main"
                or user.get("type") != "Bot" or user.get("id") not in bots):
            continue
        # Older sync branches had no docs base suffix.
        update = re.fullmatch(r"docs/core-([a-f0-9]{40})(?:-[a-f0-9]{40})?", head["ref"])
        if update and (pull_request["state"] == "open" or update[1] == core):
            return None
    return f"docs/core-{core}-{base}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", type=revision, required=True)
    parser.add_argument("--base", type=revision, required=True)
    args = parser.parse_args()
    pages = json.loads(subprocess.check_output([
        "gh", "api", "repos/{owner}/{repo}/pulls?state=all&per_page=100",
        "--paginate", "--slurp",
    ], text=True))
    branch = branch_for_update(args.revision, args.base,
                               (pull_request for page in pages for pull_request in page),
                               os.environ.get("DOCS_SYNC_BOT_ID", ""))
    if branch:
        print(branch)
    else:
        print("An update is awaiting review, or this revision was already proposed.",
              file=sys.stderr)


if __name__ == "__main__":
    main()
