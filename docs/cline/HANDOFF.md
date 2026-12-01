# One-off setup for a Cline session (VS Code, WSL)

Every step here is done once per machine. This is not a work prompt: the work prompt is
`HANDOFF.md` at the repository root, and the rules are in `.clinerules/`.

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
.venv/bin/python3 -m pip install pytest-xdist      # optional; tools/check.sh uses it if present
tools/check.sh
```

It must end with `theory: 152/152 checks passed` and `check: green`. The 47 rendered-DOM
tests need Chrome or Chromium on `PATH`; without it they skip cleanly. `node --check`
skips the same way when Node is absent.

## 3. Skills

```bash
bash tools/setup_cline_superpowers.sh
```

This fills `.cline/skills/` (gitignored). Rerun it for newer skills.

## 4. GitHub

```bash
gh auth login           # GitHub.com, HTTPS, "Login with a web browser"
gh auth setup-git
```

Push over SSH: `origin` is `git@github.com:AlleeCabral/horn-workflow.git`. The `gh` token
has no `workflow` scope, so a push that touches `.github/workflows/` over HTTPS is refused.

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

`tools/task` is the only place a session moves the board: `doctor`, `start`, `ship` and
`land` call the Jira helper for `show` and `move`, and it reads the token from the Cline
MCP settings at run time, writes nothing, and never prints it.

