"""Regression tests for the prerequisites shared by all SDLC actions."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
with patch.object(sys, "path", [str(SCRIPTS), *sys.path]):
    import github_preflight as preflight


def project(number: int = 1, **overrides: object) -> dict:
    return {
        "number": number,
        "url": f"https://github.com/users/example/projects/{number}",
        "owner": {"login": "example"},
        "closed": False,
        "viewerCanUpdate": True,
        "field": {"__typename": "ProjectV2SingleSelectField", "options": [{"id": "todo"}]},
    } | overrides


class GitHubPreflightTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.gettempdir()).resolve()
        self.remote_url = "https://github.com/example/project.git"
        self.repo = {
            "full_name": "example/project",
            "default_branch": "main",
            "has_issues": True,
            "permissions": {"push": True},
        }
        self.scopes = "repo, project"
        self.can_create_issues = True
        self.pages = [[project()]]
        self.calls: list[tuple[str, ...]] = []
        self.transport_works = True
        self.patch(preflight.shutil, "which", lambda name: name)
        self.patch(preflight, "run", self.command)

    def patch(self, target: object, name: str, replacement: object) -> None:
        change = patch.object(target, name, replacement)
        change.start()
        self.addCleanup(change.stop)

    def command(self, root: Path, *args: str, failure: str) -> str:
        self.calls.append(args)
        if args[1:] == ("--version",):
            return "version"
        if args == ("git", "rev-parse", "--show-toplevel"):
            return str(self.root)
        if args[:2] == ("git", "rev-parse"):
            return "deadbeef"
        if args[:3] == ("git", "remote", "get-url"):
            return self.remote_url
        if args[:2] == ("git", "ls-remote"):
            if not self.transport_works:
                raise preflight.PreflightError(failure)
            return "deadbeef\tHEAD"
        if args[-1] == "user":
            return f"HTTP/2 200 OK\nX-OAuth-Scopes: {self.scopes}\n\n{{}}"
        if args[-1] == "repos/example/project":
            return json.dumps(self.repo)
        if args[4:7] == ("graphql", "--paginate", "--slurp"):
            return json.dumps([{"data": {"repository": {
                "viewerCanCreateIssues": self.can_create_issues,
                "projectsV2": {"nodes": projects},
            }}} for projects in self.pages])
        self.fail(f"Unexpected command: {args}")

    def test_missing_gh_stops_before_checkout_probes(self) -> None:
        with patch.object(preflight.shutil, "which", side_effect=["git", None]):
            with self.assertRaisesRegex(preflight.PreflightError, "Install or repair gh"):
                preflight.check(self.root, "intent")
        self.assertEqual(self.calls, [("git", "--version")])

    def test_unrelated_local_remote_stops_before_github_calls(self) -> None:
        self.remote_url = "/tmp/project.git"
        with self.assertRaisesRegex(preflight.PreflightError, "GitHub clone URL"):
            preflight.check(self.root, "intent")
        self.assertFalse(any(args[:2] == ("gh", "api") for args in self.calls))

    def test_https_fetch_failure_stops_before_project_lookup(self) -> None:
        self.transport_works = False
        with self.assertRaisesRegex(preflight.PreflightError, "gh auth setup-git"):
            preflight.check(self.root, "intent")
        self.assertEqual(self.calls[-1][:2], ("git", "ls-remote"))

    def test_selects_a_project_on_a_later_page(self) -> None:
        self.pages = [[project(1, closed=True), project(2)], [project(3)]]
        with self.assertRaisesRegex(preflight.PreflightError, "example/2, example/3"):
            preflight.check(self.root, "intent")
        context = preflight.check(self.root, "intent", "Example/3", remote_name="upstream")
        self.assertEqual(context.project, "https://github.com/users/example/projects/3")
        self.assertIn(("git", "ls-remote", "--exit-code", "--", "upstream", "HEAD"), self.calls)

    def test_rejects_unusable_status(self) -> None:
        self.pages = [[project(field={"__typename": "ProjectV2SingleSelectField", "options": []})]]
        with self.assertRaisesRegex(preflight.PreflightError, "single-select Status field"):
            preflight.check(self.root, "intent")

    def test_requires_board_write_access_for_intent(self) -> None:
        self.pages = [[project(viewerCanUpdate=False)]]
        preflight.check(self.root, "objective")
        with self.assertRaisesRegex(preflight.PreflightError, "grant write access"):
            preflight.check(self.root, "intent")

    def test_read_only_oauth_scope_blocks_intent(self) -> None:
        self.scopes = "repo, read:project"
        with self.assertRaisesRegex(preflight.PreflightError, "auth refresh.*-s project"):
            preflight.check(self.root, "intent")

    def test_idea_capture_accepts_read_access_to_the_linked_project(self) -> None:
        self.pages = [[project(viewerCanUpdate=False)]]
        self.scopes = "repo, read:project"
        self.assertEqual(preflight.check(self.root, "idea").project, project()["url"])

    def test_idea_capture_requires_issues_to_be_enabled(self) -> None:
        self.repo["has_issues"] = False
        with self.assertRaisesRegex(preflight.PreflightError, "Enable Issues"):
            preflight.check(self.root, "idea")

    def test_idea_capture_requires_permission_to_create_issues(self) -> None:
        self.can_create_issues = False
        with self.assertRaisesRegex(preflight.PreflightError, "permission to create GitHub Issues"):
            preflight.check(self.root, "idea")

    def test_disallows_a_push_url_to_a_different_repo(self) -> None:
        context = preflight.check(self.root, "intent")
        with patch.object(preflight, "run", side_effect=["", "", "", "git@github.com:example/other.git"]) as run:
            with self.assertRaisesRegex(preflight.PreflightError, "same GitHub repository"):
                preflight.check_push(context, "work-branch")
        self.assertEqual(run.call_count, 4)


class DiagnosticTests(unittest.TestCase):
    def test_cli_stops_outside_a_clone_without_exposing_command_output(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            gh = root / "gh"
            gh.write_text("#!/bin/sh\necho secret-fixture >&2\n", encoding="utf-8")
            gh.chmod(0o755)
            environment = os.environ | {"PATH": f"{root}{os.pathsep}{os.environ['PATH']}"}
            result = subprocess.run(
                [sys.executable, "-B", str(SCRIPTS / "github_preflight.py"), "--action", "idea"],
                cwd=root, env=environment, capture_output=True, text=True, check=False,
            )
        self.assertEqual(result.returncode, 2)
        self.assertIn("Clone the target GitHub repository", result.stderr)
        self.assertNotIn("secret-fixture", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
