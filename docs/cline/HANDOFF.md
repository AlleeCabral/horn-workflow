# One-off setup for a Cline session

The project rules are in `.clinerules/`. A local `HANDOFF.md` may capture the
next step, but is not required for every task.

## 1. Clone, and turn the hooks on

```bash
git clone https://github.com/AlleeCabral/horn-workflow.git
cd horn-workflow
git config core.hooksPath .githooks
```

`pre-commit` refuses a commit on `main`; `commit-msg` refuses a subject whose HORN key
names another task than the branch does.

## 2. Python

```bash
python3 -m venv .venv
.venv/bin/python3 -m pip install -r requirements.txt -r requirements-dev.txt
tools/check.sh
```

The checks report their own results and skips. Browser tests need Chrome or Chromium
on `PATH`; JavaScript syntax checks need Node.

## 3. Skills

```bash
bash tools/setup_cline_superpowers.sh
```

This optional setup fills `.cline/skills/` (gitignored). Use relevant skills as
needed; the UI skill is also available at `docs/skills/hornflow-ui/SKILL.md`.

## 4. GitHub

```bash
gh auth login           # GitHub.com, HTTPS, "Login with a web browser"
gh auth setup-git
```

Use a remote and credentials authorized for the repository and changes being pushed.

## 5. Jira

The board is project HORN at https://hornflow.atlassian.net. Link it to the repository with
the **GitHub for Atlassian** app, so any branch, commit or pull request carrying `HORN-<n>`
shows on that issue.

Cline reaches Jira through the Atlassian Remote MCP server (Cline, MCP Servers, Configure):

```json
"atlassian": {
  "command": "npx",
  "args": ["-y", "mcp-remote", "https://mcp.atlassian.com/v1/sse"]
}
```

The first start opens a browser for the Atlassian login. Needs Node.js.

The GitHub workflow updates the board for keyed branches and pull requests.
`tools/task` does not call Jira, so local work does not require Jira credentials.
Never put credentials in code or logs.

## 6. Optional queue and guard

`tools/run_queue.sh` runs explicitly queued work and stops on a STOP or BLOCKED
item, a repeated item, or its run limit. The completion hook reminds Cline about
an open item but does not prevent reporting a blocker or stopping. The optional
agent-guard plugin retains the checked `tools/task land` merge path; Git hooks and
GitHub branch protections remain separate safeguards.

