# Stefan's Development Lifecycle

A reusable **Codex skill** for a solo, GitHub-native, AI-assisted software development lifecycle. Install it once and use the same actions in any project. The project repository keeps lightweight operating guides and durable project-specific guidance.

Inspired by [Anthropic's AI-Native SDLC Playbook](https://claude.com/resources/articles/the-ai-native-sdlc-playbook), adapted to GitHub Issues, Projects, PRs, and trunk-based development.

## Use it in Codex CLI/TUI

From a project directory, start `codex` and type:

| Action | Example | What happens |
| --- | --- | --- |
| **bootstrap** | `$sdlc bootstrap` | Discuss the technology stack and preferences, then open a **Bootstrap PR** containing `AGENTS.md`, `HUMANS.md`, and `TECHNOLOGY.md` as needed—without changing your current checkout |
| **objective** | `$sdlc objective` | Discuss purpose and direction, capture a normal Intent Issue, and propose `OBJECTIVE.md` in a PR after approval |
| **idea** | `$sdlc idea Explore a local cache` | Record possible future work as an `Idea:` Issue |
| **intent** | `$sdlc intent Add target exclusions` | Clarify a workstream, write the GitHub Issue body, apply labels, and plan sub-issues and reviewable PRs |

`$sdlc` activates one skill in Codex. The next word selects the action. You can also use Codex's `/skills` picker. Say “save this as an idea” to capture possible future work. Actionable requests about features, bugs, refactors, maintenance, and investigations use `intent`. Name `bootstrap` or `objective` when you want those actions.

## Install once for all projects (recommended)

The simplest update-friendly installation is a checkout plus a user-level symlink:

```sh
git clone https://github.com/st3fan/sdlc-skill.git "$HOME/.local/share/sdlc-skill"
mkdir -p "$HOME/.agents/skills"
ln -s "$HOME/.local/share/sdlc-skill/skills/sdlc" "$HOME/.agents/skills/sdlc"
```

Codex loads user skills from `~/.agents/skills` and supports symlinked skill folders. Start a new Codex session if the skill does not appear immediately. See the [Codex skills documentation](https://developers.openai.com/codex/skills).

**Alternative:** in Codex, ask its built-in installer:

```text
$skill-installer Install https://github.com/st3fan/sdlc-skill/tree/main/skills/sdlc
```

The installer copies the skill into a Codex skill directory. The symlink approach above is preferable when you want ordinary `git pull` updates.

**If you already have a skill named `sdlc` installed**, inspect it first rather than overwriting it. You need only one installed copy.

### Optional: install only for one Codex project

If you do not want user-wide installation, place a symlink to the same skill directory in just that repository:

```sh
cd /path/to/your/project
mkdir -p .agents/skills
ln -s "$HOME/.local/share/sdlc-skill/skills/sdlc" .agents/skills/sdlc
```

This does **not** copy the skill's content, but the symlink itself becomes project metadata if committed. Prefer the user-level installation above for your normal solo workflow.

## Planning is conversation-first

The **Codex conversation** is where you and the agent develop the objective or intent. Codex should show the current proposal, ask targeted questions, discuss tradeoffs, and present an approval summary **in chat**. You do **not** need to open a GitHub Issue to review or edit it yourself. Codex keeps the **Issue body** synchronized with confirmed decisions, making GitHub the durable system of record. You may edit an Issue directly if you want; Codex must re-read and respect those changes.

Example: after `$sdlc objective`, Codex should summarize the project direction, ask whether AI behavior or proposed exclusions are correct, update the Issue body as answers are confirmed, and request approval in Codex before proposing the `OBJECTIVE.md` PR.

## Capture ideas for later

Use `$sdlc idea <summary>` in Codex or file a GitHub Issue with an `Idea:` title prefix and a short description. Use `scope:idea` when the repository has that label. Ideas can stay open for discussion or be closed when you decide to drop them.

When you want to pursue one, ask Codex to turn that Issue into an Intent. The issue number and discussion carry forward, and the body keeps the original idea as a quote alongside the new intent and acceptance criteria. Implementation requires its own approval.

## Attention during execution

Once you authorize implementation, Codex handles routine code, test, documentation, and PR preparation choices without asking at every step. It investigates ordinary failures and asks when a decision would materially change the agreed outcome, scope, architecture, security, compatibility, cost, or operations. A request for a decision should include the evidence, a recommendation, and the consequences. Codex can continue unrelated authorized work while waiting for your answer. Separate approvals for merges, releases, deployments, and impactful live actions still apply.

### Packaging, distribution, and hosting are distinct decisions

Bootstrap records **how software is packaged**, **how someone obtains it**, **where it runs**, and **how it is deployed/operated**. Questions are tailored to the type of project instead of assuming every project needs a container, Docker Compose, or Kubernetes.

For a CLI, this may mean a native executable distributed through GitHub Releases, with hosting and deployment marked **Not applicable**. For a service, it might mean a container image deployed by Docker Compose on a VPS. For a library, publishing to a package registry may be all that's needed. **Undecided** is a valid answer for a relevant choice that should be deferred; prefer the simplest option that solves today's requirements.

## Start a new project

1. Create or choose a GitHub repository with a default branch, then clone it locally. Git, Python 3.10 or newer, and an authenticated GitHub CLI (`gh`) are required.
2. Create an open GitHub Project with a single-select **Status** field and at least one option. From the repository's **Projects** tab, link the Project and make sure your `gh` account has access. Intent work requires Project write access. For a `gh` OAuth token, grant the Project scope with `gh auth refresh -s project`. Start Codex from the clone after completing this setup. [GitHub's Project linking instructions](https://docs.github.com/en/issues/planning-and-tracking-with-projects/managing-your-project/adding-your-project-to-a-repository)
3. Run `$sdlc bootstrap`. Codex inspects the repository, identifies whether it is a CLI, library, service, or app, and asks focused questions about languages, frameworks, storage, **packaging**, **distribution**, **hosting**, **deployment**, tooling, and engineering preferences *where relevant*. A CLI can have no hosting, and an early project may leave deployment **Undecided**. Prefer the simplest current fit. Codex presents the `TECHNOLOGY.md` draft for approval in conversation, then opens a **Bootstrap: Stefan's Development Lifecycle** PR with `AGENTS.md`, `HUMANS.md`, and the technology policy. Review and merge the PR.
4. Run `$sdlc objective`. Codex asks focused questions about purpose, audience, outcomes, direction, non-goals, and principles. It records the proposal in a regular GitHub Intent Issue body, then opens a PR for `OBJECTIVE.md` after your approval.
5. Run `$sdlc intent <work to pursue>` to begin another stream of work. Use `$sdlc idea <summary>` to save a possibility for later.

No special Issue #1, Version Issue, or version-based PR stack is required. For an existing repository, the skill adapts its guidance while retaining existing security and operational constraints.

### Check GitHub access

The skill runs preflight before every action, including first-time bootstrap. You can run it from the clone to check setup yourself. Use the script path from your skill installation.

```sh
python3 "$HOME/.local/share/sdlc-skill/skills/sdlc/scripts/github_preflight.py" --action bootstrap
```

Preflight uses `origin` by default. Pass `--remote NAME` for a different target remote and `--project OWNER/NUMBER` when several open Projects are linked. Use the same selections for any direct Bootstrap PR commands. Before pushing, use `--push-branch BRANCH` to check repository write access, Git identity, and push transport. GitHub can still enforce branch rules on the real push.

Preflight checks Git with the clone's configured SSH or HTTPS transport. For SSH on macOS or Linux, check the key, the agent, and the verified GitHub host key. For HTTPS, `gh auth login --git-protocol https` and `gh auth setup-git` let Git use `gh` as a credential helper. To migrate an existing clone from SSH to HTTPS, update its `origin` URL and any separate push URL too. [GitHub SSH troubleshooting](https://docs.github.com/en/authentication/troubleshooting-ssh) · [GitHub CLI authentication](https://docs.github.com/en/github-cli/github-cli/authenticating-with-github-cli)

## Where artifacts live

| Artifact | Scope | Purpose |
| --- | --- | --- |
| `skills/sdlc/SKILL.md` + references | **Global SDLC** | Rules for bootstrap, objective, idea, intent, and the GitHub-native lifecycle |
| `skills/sdlc/assets/*` + bootstrap scripts | **Global SDLC** | Canonical managed sections, safe updater, and branch/PR orchestration |
| `AGENTS.md` | **Project-specific + managed global section** | Local agent instructions, safety constraints, and pointer to the skill |
| `HUMANS.md` | **Project-specific + managed global section** | How humans invoke the skill and interact with this repository |
| `TECHNOLOGY.md` | **Project-specific** | Selected stack; packaging and distribution; applicable hosting and deployment; preferences, rationale, constraints, and open choices |
| `OBJECTIVE.md` | **Project-specific** | Enduring project purpose, direction, outcomes, and non-goals |
| `VERSIONS.md` (optional) | **Project-specific** | Versioning and release policy; never assumed globally |
| GitHub Intent Issue **body** | **Per workstream** | Intent, requirements, design, plan, decisions, acceptance criteria |
| GitHub Idea Issue | **Per idea** | A short record of possible future work |
| GitHub sub-issues, labels, Project | **Per workstream** | Deliverable decomposition, classification, status |
| GitHub PRs / PR stacks, CI | **Per workstream** | Reviewable code delivery and validation |
| GitHub Wiki | **Project-specific** | Durable technical and operational knowledge |

`OBJECTIVE.md` is a durable charter; `TECHNOLOGY.md` is a separately maintained project stack policy. Neither is a detailed feature specification or roadmap. Implementation plans remain in Issue bodies, **not** in committed `intent.md`/`spec.md`/`plan.md` or GitHub Issue Artifacts.

Work merges in small safe slices into the default branch; releases happen separately on human request, following that project's `VERSIONS.md` if present.

## Update the skill and project guides

```sh
git -C "$HOME/.local/share/sdlc-skill" pull --ff-only
```

Then from each project that you want to refresh, run `$sdlc bootstrap` again to **open a new Bootstrap PR**. Codex preserves an existing `TECHNOLOGY.md` unless you choose to revise it. If nothing has changed, it reports the artifacts are current without creating an empty PR.

The bootstrap script replaces only the text between `<!-- sdlc:managed:start -->` and `<!-- sdlc:managed:end -->`. It never overwrites custom text outside those markers. For **previously unmanaged** documents, it appends a managed section for review rather than replacing old rules. Codex should reconcile contradictory legacy instructions with you.

The actual `$sdlc bootstrap` action previews an isolated worktree and then opens a PR from a temporary branch based on the remote default branch. It stages only `AGENTS.md`, `HUMANS.md`, and `TECHNOLOGY.md` (when new or changed), leaves your current checkout unchanged, and never merges the PR. In addition to the preflight, bootstrap requires a **clean worktree**. An existing open Bootstrap PR is reported instead of creating a duplicate.

You can inspect the proposed changes **without creating a PR**. When the project lacks `TECHNOLOGY.md` or you approved a new version, Codex writes the completed draft to a temporary file outside the repository and passes it to both commands:

```sh
python3 "$HOME/.local/share/sdlc-skill/skills/sdlc/scripts/bootstrap_pr.py" \
  --root . --technology-file /tmp/approved-technology.md --dry-run
python3 "$HOME/.local/share/sdlc-skill/skills/sdlc/scripts/bootstrap_pr.py" \
  --root . --technology-file /tmp/approved-technology.md
```

For an existing project with an approved, unchanged `TECHNOLOGY.md`, omit `--technology-file`. The low-level updater does not generate technology decisions; Codex gets them from the conversation.

Codex normally runs this for you. The low-level `scripts/bootstrap.py` updates files in a provided directory and is used **only inside** the Bootstrap PR workflow; running that helper by itself is not a completed bootstrap. No project needs a copy of either script.

## Development and tests

Skill layout:

```text
skills/sdlc/
  SKILL.md
  agents/openai.yaml
  assets/AGENTS.md
  assets/HUMANS.md
  references/bootstrap.md
  references/technology.md
  references/objective.md
  references/idea.md
  references/intent.md
  scripts/bootstrap.py
  scripts/bootstrap_pr.py
  scripts/github_preflight.py
  tests/test_bootstrap.py
  tests/test_bootstrap_pr.py
  tests/test_github_preflight.py
```

Run tests from the skill repository root:

```sh
python3 -m unittest discover -s skills/sdlc/tests -v
```

The bundled scripts require Python 3.10 or newer and use the standard library.

## Scope

This is built for **one developer working in a single repository or monorepo**. It should translate to teams, but shared ownership, concurrent work on a single intent, and multiple independent repositories require additional coordination decisions. A monorepo may make agentic work easier when related code needs to change together; that remains a working hypothesis rather than a universal rule.
