#!/usr/bin/env python3
"""Check the local clone, GitHub access, and linked Project before SDLC work."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
from typing import NamedTuple
from urllib.parse import urlsplit


TIMEOUT = 30
PROJECT_QUERY = """
query($owner: String!, $name: String!, $endCursor: String) {
  repository(owner: $owner, name: $name) {
    viewerCanCreateIssues
    projectsV2(first: 50, after: $endCursor) {
      pageInfo { hasNextPage endCursor }
      nodes {
        number url closed viewerCanUpdate
        owner { ... on Organization { login } ... on User { login } }
        field(name: "Status") {
          __typename
          ... on ProjectV2SingleSelectField { options { id } }
        }
      }
    }
  }
}
"""


class PreflightError(ValueError):
    """A failed prerequisite with instructions safe to show to the user."""


class Remote(NamedTuple):
    host: str
    repository: str
    transport: str


class Context(NamedTuple):
    root: Path
    remote_name: str
    remote: Remote
    default_branch: str
    project: str
    can_push: bool

    @property
    def github_repo(self) -> str:
        return f"{self.remote.host}/{self.remote.repository}"


def run(root: Path, *args: str, failure: str) -> str:
    environment = os.environ | {
        "GH_PROMPT_DISABLED": "1",
        "GIT_OPTIONAL_LOCKS": "0",
        "GIT_TERMINAL_PROMPT": "0",
        "SSH_ASKPASS_REQUIRE": "never",
        "GCM_INTERACTIVE": "never",
    }
    try:
        # Detach from the controlling terminal so SSH cannot ask for input there.
        with subprocess.Popen(
            args, cwd=root, env=environment, start_new_session=True,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, encoding="utf-8", errors="replace",
        ) as process:
            try:
                output, _ = process.communicate(timeout=TIMEOUT)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.communicate()
                raise PreflightError(f"Check timed out after {TIMEOUT} seconds. {failure}") from None
    except OSError:
        raise PreflightError(failure) from None
    if process.returncode:
        # Command arguments and output can contain remote credentials.
        raise PreflightError(failure)
    return output.strip()


def parse_remote(url: str) -> Remote:
    """Resolve the repository identity without retaining credentials from the URL."""
    if "://" in url:
        parsed = urlsplit(url)
        scheme, host, path = parsed.scheme, parsed.hostname or "", parsed.path.lstrip("/")
    else:
        match = re.fullmatch(r"(?:[^@/:]+@)?([a-zA-Z0-9.-]+):([^:]+)", url)
        scheme, host, path = ("ssh", *match.groups()) if match else ("", "", "")
    repository = path.rstrip("/").removesuffix(".git")
    if (
        scheme not in {"ssh", "https"}
        or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.-]*", host)
        or not re.fullmatch(r"[\w.-]+/[\w.-]+", repository, re.ASCII)
        or any(part in {".", ".."} for part in repository.split("/"))
    ):
        raise PreflightError("Use the target GitHub repository's SSH or HTTPS URL.")
    host = "github.com" if host.lower() == "ssh.github.com" else host.lower()
    return Remote(host, repository, scheme)


def transport_help(remote: Remote) -> str:
    if remote.transport == "ssh":
        return "Check your SSH key, ssh-agent, verified host key, and repository access."
    return (
        f"Check your HTTPS credentials. If using gh as the credential helper, run "
        f"`gh auth login --hostname {remote.host} --git-protocol https` and "
        f"`gh auth setup-git --hostname {remote.host}`."
    )


def select_project(projects: list[dict], selection: str | None, require_write: bool) -> str:
    open_projects = {
        f"{project['owner']['login']}/{project['number']}": project
        for project in projects if project and not project["closed"]
    }
    if not open_projects:
        raise PreflightError(
            "No open GitHub Project is visible for this repository. Create or reopen a Project, "
            "link it from the repository's Projects tab, and verify your account has access."
        )
    if selection is None and len(open_projects) == 1:
        selection = next(iter(open_projects))
    key = next((key for key in open_projects if key.lower() == (selection or "").lower()), None)
    if key is None:
        choices = ", ".join(sorted(open_projects))
        raise PreflightError(f"Select an open linked GitHub Project with --project OWNER/NUMBER. Available: {choices}.")
    project = open_projects[key]
    field = project["field"] or {}
    if field.get("__typename") != "ProjectV2SingleSelectField" or not field.get("options"):
        raise PreflightError(f"Configure a single-select Status field with at least one option on Project {key}.")
    if require_write and not project["viewerCanUpdate"]:
        raise PreflightError(f"Ask a Project admin to grant write access to Project {key}.")
    return project["url"]


def check(root: Path, action: str, project: str | None = None, remote_name: str = "origin") -> Context:
    uses_issues = action in {"objective", "idea", "intent"}
    for tool in ("git", "gh"):
        failure = f"Install or repair {tool} and make sure it is available on PATH."
        if shutil.which(tool) is None:
            raise PreflightError(failure)
        run(root, tool, "--version", failure=failure)

    clone_help = "Clone the target GitHub repository and rerun the SDLC action from that checkout."
    root = Path(run(root, "git", "rev-parse", "--show-toplevel", failure=clone_help)).resolve()
    run(root, "git", "rev-parse", "--verify", "HEAD^{commit}", failure=clone_help)
    if action == "bootstrap" and run(
        root, "git", "status", "--porcelain", "--untracked-files=all", failure=clone_help,
    ):
        raise PreflightError("The worktree is not clean. Commit or stash unrelated edits first.")
    remote_help = f"Set the target GitHub clone URL on remote {remote_name}, or select it with --remote NAME."
    urls = run(root, "git", "remote", "get-url", "--all", "--", remote_name, failure=remote_help).splitlines()
    if not urls:
        raise PreflightError(clone_help)
    try:
        remote = parse_remote(urls[0])
    except ValueError:
        raise PreflightError(remote_help) from None

    auth_help = (
        f"GitHub CLI authentication failed on {remote.host}. Check network access and the active account "
        f"with `gh auth status --hostname {remote.host}`, or sign in with `gh auth login --hostname {remote.host}`."
    )
    auth = run(root, "gh", "api", "--hostname", remote.host, "--include", "user", failure=auth_help)
    scopes = re.search(r"^x-oauth-scopes:[ \t]*([^\n]*)", auth, re.IGNORECASE | re.MULTILINE)
    repo_help = f"Check that your gh account can access {remote.repository} on {remote.host}."
    settings = run(root, "gh", "api", "--hostname", remote.host, f"repos/{remote.repository}", failure=repo_help)
    try:
        repo = json.loads(settings)
        default_branch = repo["default_branch"]
        full_name = repo["full_name"].lower()
        can_push = bool(repo["permissions"]["push"])
    except (ValueError, KeyError, TypeError, AttributeError):
        raise PreflightError(repo_help) from None
    if full_name != remote.repository.lower():
        raise PreflightError(f"Update remote {remote_name} to use the current GitHub repository name.")
    if repo.get("archived") or repo.get("disabled"):
        raise PreflightError("Use an active GitHub repository. Restore this repository if work should resume here.")
    if not default_branch:
        raise PreflightError("Initialize the GitHub repository with a default branch and clone it before starting SDLC.")
    if uses_issues and not repo.get("has_issues"):
        raise PreflightError("Enable Issues in the repository settings for this SDLC action.")

    run(
        root, "git", "ls-remote", "--exit-code", "--", remote_name, "HEAD",
        failure=f"Git could not read remote {remote_name}. {transport_help(remote)}",
    )
    owner, name = remote.repository.split("/")
    scope_help = f"For a gh-managed OAuth token, run `gh auth refresh --hostname {remote.host} -s project`."
    project_help = f"Cannot read linked GitHub Projects. Check your Project access and GitHub CLI version. {scope_help}"
    output = run(
        root, "gh", "api", "--hostname", remote.host, "graphql", "--paginate", "--slurp",
        "-f", f"query={PROJECT_QUERY}", "-f", f"owner={owner}", "-f", f"name={name}",
        failure=project_help,
    )
    try:
        pages = [page["data"]["repository"] for page in json.loads(output)]
        can_create_issues = pages[0]["viewerCanCreateIssues"]
        projects = [node for page in pages for node in page["projectsV2"]["nodes"]]
    except (ValueError, KeyError, TypeError, IndexError):
        raise PreflightError(project_help) from None
    if uses_issues and not can_create_issues:
        raise PreflightError("Ask a repository admin to grant permission to create GitHub Issues.")
    if action == "intent" and scopes and scopes[1].strip():
        if "project" not in {scope.strip() for scope in scopes[1].split(",")}:
            raise PreflightError(f"Intent requires a token that can update GitHub Projects. {scope_help}")
    try:
        selected = select_project(projects, project, require_write=action == "intent")
    except (KeyError, TypeError, AttributeError):
        raise PreflightError(project_help) from None
    return Context(root, remote_name, remote, default_branch, selected, can_push)


def check_push(context: Context, branch: str) -> None:
    root, remote_name, remote = context.root, context.remote_name, context.remote
    ref = f"refs/heads/{branch}"
    run(root, "git", "check-ref-format", ref, failure="Supply a valid destination branch name for the push check.")
    if branch == context.default_branch:
        raise PreflightError("Use a short-lived branch for SDLC work. The default branch is protected by the workflow.")
    if not context.can_push:
        raise PreflightError("Ask a repository admin to grant your active gh account repository write access.")
    identity_help = "Configure Git author identity with `git config user.name` and `git config user.email`."
    for identity in ("GIT_AUTHOR_IDENT", "GIT_COMMITTER_IDENT"):
        run(root, "git", "var", identity, failure=identity_help)

    push_url_help = f"Configure one push URL for {remote_name} pointing to the same GitHub repository as the fetch URL."
    urls = run(
        root, "git", "remote", "get-url", "--push", "--all", "--", remote_name, failure=push_url_help,
    ).splitlines()
    try:
        push_remote = parse_remote(urls[0]) if len(urls) == 1 else None
    except ValueError:
        raise PreflightError(push_url_help) from None
    if not push_remote or (push_remote.host, push_remote.repository.lower()) != (
        remote.host, remote.repository.lower()
    ):
        raise PreflightError(push_url_help)
    run(
        root, "git", "-c", "push.followTags=false", "push", "--dry-run", "--no-verify",
        "--recurse-submodules=no", "--", remote_name, f"HEAD:{ref}",
        failure=f"Git could not dry-run a push to remote {remote_name}. {transport_help(push_remote)}",
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="Path in the target clone")
    parser.add_argument("--action", required=True, choices=("bootstrap", "objective", "idea", "intent"))
    parser.add_argument("--remote", default="origin", metavar="NAME", help="Target Git remote (default: origin)")
    parser.add_argument("--project", metavar="OWNER/NUMBER", help="Select one of several open linked Projects")
    parser.add_argument("--push-branch", metavar="BRANCH", help="Also check write access, identity and push transport")
    args = parser.parse_args()
    try:
        context = check(args.root, args.action, args.project, args.remote)
        if args.push_branch:
            check_push(context, args.push_branch)
    except PreflightError as error:
        print(f"sdlc preflight: {error}", file=sys.stderr)
        return 2
    print(f"SDLC preflight passed for {context.github_repo} and {context.project}.")
    if args.push_branch:
        print("Push transport passed. GitHub may still enforce branch rules on the real push.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
