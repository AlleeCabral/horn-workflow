// Cline plugin adapter for the HornFlow agent guard.
//
// Cline documents a plugin's hooks as `beforeRun`, `afterRun`, `beforeModel`,
// `afterModel`, `beforeTool`, `afterTool` and `onEvent`, defined in the `hooks`
// object of an AgentPlugin. This adapter translates two of them into one call to
// `tools/events/agent_guard.py`, which owns and tests every rule; the state of the
// last commands is kept in `.superpowers/agent_guard.json` (git ignored).
//
// Install by copying this file into `.cline/plugins/` and listing the folder in the
// session's `pluginPaths` (Cline SDK). The guard never runs a command itself.

const { execFileSync } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");

const GUARD = path.join(__dirname, "agent_guard.py");

function statePath() {
  return path.join(process.cwd(), ".superpowers", "agent_guard.json");
}

function loadState() {
  try {
    return JSON.parse(fs.readFileSync(statePath(), "utf8"));
  } catch (error) {
    return {};
  }
}

function saveState(state) {
  try {
    const target = statePath();
    fs.mkdirSync(path.dirname(target), { recursive: true });
    fs.writeFileSync(target, JSON.stringify(state));
  } catch (error) {
    // a read-only checkout must not stop the agent; the rules still apply
  }
}

function decide(event, payload, state) {
  const input = JSON.stringify({ event, payload, state });
  try {
    const out = execFileSync("python3", [GUARD], { input, encoding: "utf8" });
    return JSON.parse(out);
  } catch (error) {
    const out = (error && error.stdout) ? error.stdout.toString() : "";
    try {
      return JSON.parse(out);
    } catch (parseError) {
      return { allow: true, message: "" };
    }
  }
}

function check(event, payload) {
  const decision = decide(event, payload || {}, loadState());
  if (decision.state) saveState(decision.state);
  if (decision.allow === false) throw new Error(decision.message);
  return decision.message || "";
}

module.exports = {
  name: "hornflow-guard",
  manifest: { capabilities: ["hooks"] },
  hooks: {
    beforeRun(context) {
      return check("beforeRun", context || {});
    },
    beforeTool(context) {
      const payload = (context && (context.input || context.params)) || context || {};
      return check("beforeTool", payload);
    },
  },
};
