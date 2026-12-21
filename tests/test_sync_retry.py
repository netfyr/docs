import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]
CORE = "b" * 40
LEGACY_BRANCH = f"docs/core-{CORE}"
WORKFLOW = ROOT / ".github/workflows/sync-core.yml"


def update_pr(branch, state="open", bot_id=41898282):
    return {
        "state": state,
        "user": {"id": bot_id, "type": "Bot"},
        "head": {"ref": branch, "repo": {"full_name": "netfyr/docs"}},
        "base": {"ref": "main", "repo": {"full_name": "netfyr/docs"}},
    }


class SyncTriggerTests(unittest.TestCase):
    def test_dispatch_only_selects_current_main_commits(self):
        workflow = yaml.load(WORKFLOW.read_text(), Loader=yaml.BaseLoader)
        self.assertEqual(workflow["on"]["repository_dispatch"]["types"], ["core-updated"])
        self.assertIn("workflow_dispatch", workflow["on"])
        self.assertEqual(workflow["on"]["schedule"], [{"cron": "27 4 * * 1"}])
        self.assertEqual(workflow["concurrency"]["cancel-in-progress"], "false")
        candidate = workflow["jobs"]["candidate"]
        refs = [(step["with"].get("repository", "netfyr/docs"), step["with"]["ref"])
                for step in candidate["steps"] if step.get("uses", "").startswith("actions/checkout@")]
        self.assertEqual(refs, [("netfyr/docs", "main"), ("netfyr/netfyr", "main")])
        self.assertNotIn("client_payload", WORKFLOW.read_text())

    def test_only_pr_creation_can_authenticate_as_app(self):
        jobs = yaml.safe_load(WORKFLOW.read_text())["jobs"]
        for job, config in jobs.items():
            if job != "open":
                self.assertNotIn("id-token", config["permissions"])
                self.assertNotIn("environment", config)
        opener = jobs["open"]
        self.assertEqual(opener["environment"]["name"], "docs-sync")
        self.assertEqual(opener["permissions"]["id-token"], "write")
        self.assertEqual(opener["permissions"]["contents"], "read")
        actions = [step for step in opener["steps"] if "uses" in step]
        self.assertEqual(len(actions), 1)
        self.assertRegex(actions[0]["uses"], r"^actions/create-github-app-token@[0-9a-f]{40}$")
        self.assertEqual(set(actions[0]["with"]), {"client-id", "permission-pull-requests"})
        self.assertEqual(actions[0]["with"]["permission-pull-requests"], "write")


class SyncRetryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.checkout = self.root / "checkout"
        self.checkout.mkdir()
        self.remote = self.root / "remote.git"
        self.fixture = self.root / "github.json"
        self.created = self.root / "created-pr.json"
        self.outputs = self.root / "outputs"
        binary_dir = self.root / "bin"
        binary_dir.mkdir()
        self.env = {
            **os.environ,
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "Sync test",
            "GIT_AUTHOR_EMAIL": "sync@example.test",
            "GIT_COMMITTER_NAME": "Sync test",
            "GIT_COMMITTER_EMAIL": "sync@example.test",
            "GH_REPO": "netfyr/docs",
            "GH_TOKEN": "workflow-token",
            "DOCS_SYNC_BOT_ID": "",
            "GITHUB_OUTPUT": str(self.outputs),
            "CORE_REVISION": CORE,
            "RUNNER_TEMP": str(self.root),
            "SYNC_FIXTURE": str(self.fixture),
            "SYNC_CREATED_PR": str(self.created),
            "SYNC_REMOTE": str(self.remote),
            "PATH": str(binary_dir) + os.pathsep + os.environ["PATH"],
        }
        gh = binary_dir / "gh"
        gh.write_text('''#!/usr/bin/env python3
import json
import os
from pathlib import Path
import sys

args = sys.argv[1:]
fixture = json.loads(Path(os.environ["SYNC_FIXTURE"]).read_text())
if args[0] == "api":
    endpoint = args[1]
    if endpoint == "users/docs-update%5Bbot%5D":
        print("1234")
    elif endpoint.endswith("/commits/main"):
        print(fixture["base"])
    elif "/git/ref/heads/" in endpoint:
        import subprocess
        branch = endpoint.split("/git/ref/heads/")[1]
        print(subprocess.check_output(["git", "--git-dir", os.environ["SYNC_REMOTE"],
                                       "rev-parse", "refs/heads/" + branch], text=True).strip())
    elif endpoint == "repos/netfyr/docs/pulls":
        fields = dict(args[i+1].split("=", 1) for i, arg in enumerate(args) if arg == "-f")
        fields["actor"] = os.environ["GH_TOKEN"]
        Path(os.environ["SYNC_CREATED_PR"]).write_text(json.dumps(fields))
    elif "/pulls?" in endpoint:
        if fixture.get("api_failure"):
            sys.exit(42)
        pages = fixture["pages"] if "--paginate" in args else fixture["pages"][:1]
        if "--slurp" in args:
            print(json.dumps(pages))
        else:
            for page in pages:
                print(json.dumps(page))
    else:
        raise SystemExit(f"unexpected API endpoint: {endpoint}")
elif args == ["auth", "setup-git"]:
    assert os.environ["GH_TOKEN"] == "workflow-token"
else:
    raise SystemExit(f"unexpected gh command: {args}")
''')
        gh.chmod(0o755)
        self.git("init", "--bare", str(self.remote))
        self.git("init", "-b", "main")
        self.git("remote", "add", "origin", str(self.remote))
        self.write("README.md", "Original guide\n")
        self.write("core-ref.json", json.dumps({"revision": "a" * 40}))
        self.write("docs/reference/fields.md", "Original fields\n")
        self.write("docs/reference/schemas/base.json", "{}\n")
        self.write("checks/examples/Cargo.toml", "original manifest\n")
        self.write("checks/examples/Cargo.lock", "original lockfile\n")
        for script in (ROOT / "scripts").glob("*.py"):
            self.write(f"scripts/{script.name}", script.read_text())
        self.git("add", ".")
        self.git("commit", "-m", "Initial docs")
        self.git("switch", "-c", LEGACY_BRANCH)
        self.write("core-ref.json", json.dumps({"revision": CORE}))
        self.write("docs/reference/fields.md", "Old generated fields\n")
        self.git("commit", "-am", "Orphaned core update")
        self.orphan = self.git("rev-parse", "HEAD")
        self.git("push", "origin", LEGACY_BRANCH)
        self.git("switch", "main")
        self.git("update-ref", "-d", f"refs/heads/{LEGACY_BRANCH}", self.orphan)
        self.write("README.md", "Updated guide\n")
        self.git("add", ".")
        self.git("commit", "-m", "Update guides and generator")
        self.base = self.git("rev-parse", "HEAD")
        self.git("push", "origin", "main")
        self.env["DOCS_BASE"] = self.base
        self.github()
        self.write("core-ref.json", json.dumps({"revision": CORE}))
        self.write("docs/reference/fields.md", "New generated fields\n")
        self.write("checks/examples/Cargo.toml", "updated manifest\n")
        self.write("checks/examples/Cargo.lock", "updated lockfile\n")
        self.body = "Update the reference.\n\n[Core changes](https://github.com/netfyr/netfyr)\n"
        self.write("../core-update.md", self.body)
        workflow = yaml.safe_load(WORKFLOW.read_text())
        self.publish = next(step["run"] for step in workflow["jobs"]["propose"]["steps"]
                            if step.get("id") == "publish")
        self.open_pr = next(step["run"] for step in workflow["jobs"]["open"]["steps"]
                            if step.get("name") == "Open update PR")

    def write(self, name, content):
        target = self.checkout / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)

    def git(self, *args, check=True):
        result = subprocess.run(["git", *args], cwd=self.checkout, env=self.env,
                                text=True, capture_output=True)
        if check and result.returncode:
            self.fail(f"git {args}: {result.stdout}{result.stderr}")
        return result.stdout.strip()

    def github(self, pages=None, api_failure=False, base=None):
        self.fixture.write_text(json.dumps({
            "base": base or self.base, "pages": pages or [[]], "api_failure": api_failure,
        }))

    def run_step(self, script, cwd, **env):
        return subprocess.run(["bash", "-e", "-o", "pipefail", "-c", script],
                              cwd=cwd, env={**self.env, **env}, text=True, capture_output=True)

    def run_publish(self, new_base=None, **overrides):
        self.outputs.write_text("")
        published = self.run_step(self.publish, self.checkout)
        if published.returncode or not self.outputs.read_text():
            return published
        if new_base:
            self.github(base=new_base)
        outputs = dict(line.split("=", 1) for line in self.outputs.read_text().splitlines())
        inputs = dict(BRANCH=outputs["branch"], HEAD_SHA=outputs["head"],
                      BODY=json.loads(outputs["body"]), APP_CLIENT_ID="", APP_TOKEN="",
                      APP_SLUG="", BOT_ID="")
        return self.run_step(self.open_pr, self.root, **{**inputs, **overrides})

    def seed_candidate(self, branch, guide="Updated guide\n", parent=None):
        self.write("README.md", guide)
        self.git("add", ".")
        tree = self.git("write-tree")
        commit = self.git("commit-tree", tree, "-p", parent or self.base, "-m", "Existing candidate")
        self.git("push", "origin", f"{commit}:refs/heads/{branch}")
        self.git("restore", "--source", self.base, "--staged", "--worktree", "README.md")
        return commit

    def test_retry_after_docs_advance_preserves_guides_and_orphan_branch(self):
        result = self.run_publish()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        proposal = json.loads(self.created.read_text())
        branch = proposal["head"]
        self.assertEqual(proposal["actor"], "workflow-token")
        self.assertEqual(proposal["body"], self.body)
        self.assertEqual(proposal["base"], "main")
        self.assertNotEqual(branch, LEGACY_BRANCH)
        self.assertEqual(self.git("show", f"origin/{branch}:README.md"), "Updated guide")
        self.assertEqual(self.git("show", f"origin/{branch}:docs/reference/fields.md"),
                         "New generated fields")
        self.assertEqual(self.git("rev-parse", f"origin/{LEGACY_BRANCH}"), self.orphan)

    def test_retry_reuses_identical_candidate(self):
        branch = f"{LEGACY_BRANCH}-{self.base}"
        existing = self.seed_candidate(branch)
        result = self.run_publish()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(self.created.exists())
        self.assertEqual(self.git("rev-parse", f"origin/{branch}"), existing)

    def test_retry_does_not_overwrite_changes_to_existing_candidate(self):
        branch = f"{LEGACY_BRANCH}-{self.base}"
        existing = self.seed_candidate(branch, guide="Manual branch edit\n")
        result = self.run_publish()
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.created.exists())
        self.assertEqual(self.git("rev-parse", f"origin/{branch}"), existing)

    def test_retry_cannot_adopt_same_files_from_an_unrelated_parent(self):
        branch = f"{LEGACY_BRANCH}-{self.base}"
        existing = self.seed_candidate(branch, parent=self.orphan)
        result = self.run_publish()
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.created.exists())
        self.assertEqual(self.git("rev-parse", f"origin/{branch}"), existing)

    def test_closed_update_is_not_reproposed_after_docs_advance(self):
        for branch in [LEGACY_BRANCH, f"{LEGACY_BRANCH}-{'c' * 40}"]:
            with self.subTest(branch=branch):
                self.github(pages=[[], [update_pr(branch, "closed")]])
                result = self.run_publish()
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertFalse(self.created.exists())
                self.assertEqual(self.git("rev-parse", "HEAD"), self.base)

    def test_open_update_for_another_core_revision_blocks_new_proposal(self):
        self.github(pages=[[update_pr(f"docs/core-{'d' * 40}-{self.base}")]])
        result = self.run_publish()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(self.created.exists())

    def test_open_app_update_on_later_page_blocks_new_proposal(self):
        self.env["DOCS_SYNC_BOT_ID"] = "1234"
        self.github(pages=[[update_pr("docs/other")], [update_pr(f"{LEGACY_BRANCH}-{self.base}", bot_id=1234)]])
        result = self.run_publish()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(self.created.exists())

    def test_unrelated_prs_do_not_block_the_update(self):
        branch = f"{LEGACY_BRANCH}-{self.base}"
        fork = update_pr(branch)
        fork["head"]["repo"]["full_name"] = "contributor/docs"
        deleted = update_pr(branch, "closed")
        deleted["head"]["repo"] = None
        other_base = update_pr(branch)
        other_base["base"]["ref"] = "release"
        user = update_pr(branch)
        user["user"]["type"] = "User"
        self.github(pages=[[fork, deleted, other_base, user, update_pr(branch, bot_id=1234),
                            update_pr("docs/core-not-an-update"), update_pr(branch + "-more", "closed")]])
        result = self.run_publish()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads(self.created.read_text())["head"], branch)

    def test_api_failure_stops_publication(self):
        self.github(api_failure=True)
        result = self.run_publish()
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.created.exists())

    def test_app_token_opens_pr_for_matching_bot(self):
        result = self.run_publish(APP_CLIENT_ID="client", APP_TOKEN="app-token",
                                  APP_SLUG="docs-update", BOT_ID="1234")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads(self.created.read_text())["actor"], "app-token")

    def test_wrong_bot_cannot_open_pr(self):
        result = self.run_publish(APP_CLIENT_ID="client", APP_TOKEN="app-token",
                                  APP_SLUG="docs-update", BOT_ID="8888")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.created.exists())

    def test_missing_app_token_does_not_fall_back_to_workflow_token(self):
        result = self.run_publish(APP_CLIENT_ID="client", BOT_ID="1234")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.created.exists())

    def test_partial_app_configuration_cannot_fall_back(self):
        result = self.run_publish(BOT_ID="1234")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.created.exists())

    def test_changed_docs_base_cannot_open_pr(self):
        result = self.run_publish(new_base="0" * 40)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Docs main or the update branch changed", result.stdout)
        self.assertFalse(self.created.exists())

    def test_unexpected_branch_cannot_open_pr(self):
        result = self.run_publish(BRANCH="main")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Unexpected update branch", result.stdout)
        self.assertFalse(self.created.exists())

    def test_changed_branch_cannot_open_pr(self):
        result = self.run_publish(HEAD_SHA="0" * 40)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.created.exists())

    def test_newer_revision_after_an_earlier_pr_closed(self):
        self.github(pages=[[update_pr(f"docs/core-{'d' * 40}", "closed")]])
        result = self.run_publish()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads(self.created.read_text())["head"], f"{LEGACY_BRANCH}-{self.base}")


if __name__ == "__main__":
    unittest.main()
