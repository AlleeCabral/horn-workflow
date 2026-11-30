# Superpowers bootstrap

Skills live in `.cline/skills/<name>/SKILL.md` (gitignored; `bash tools/setup_cline_superpowers.sh`
installs or refreshes them). Before a non-trivial task, list that folder and read the
`SKILL.md` files that apply. They are the process, not decoration.

The usual set: `brainstorming` (unless an approved plan covers the task), `writing-plans`,
`executing-plans`, `test-driven-development`, `systematic-debugging`,
`verification-before-completion`, `requesting-code-review`.

Plans name skills as `superpowers:writing-plans`; in Cline that is
`.cline/skills/writing-plans/SKILL.md`. `subagent-driven-development` needs subagents Cline
does not have: use `executing-plans`, and run the review step of `requesting-code-review`
in a NEW Cline task that sees only the diff, the plan task and the spec.

