"""The UI skill is part of the repository, and the installer puts it where Cline reads it.

`.cline/skills/` is gitignored and recreated by `tools/setup_cline_superpowers.sh`, so a
project skill only exists for the next session if (a) it is committed under
`docs/skills/<name>/SKILL.md`, (b) the installer copies that folder, and (c) the
workflow rules point at the installed copy. This test pins all three.

Run standalone:   python3 tests/test_skill_setup.py
Run under pytest: python3 -m pytest tests/test_skill_setup.py -q
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "setup_cline_superpowers.sh"
SKILL = ROOT / "docs" / "skills" / "hornflow-ui" / "SKILL.md"
RULES = ROOT / ".clinerules" / "10-hornflow-workflow.md"


def test_the_ui_skill_is_committed_with_its_name_and_both_required_sections():
    text = SKILL.read_text(encoding="utf-8")
    assert "name: hornflow-ui" in text
    assert "## 9. Visual check before the pull request" in text
    assert "## 10. Review checklist" in text


def test_the_installer_copies_every_project_skill_on_top_of_the_third_party_ones():
    script = SCRIPT.read_text(encoding="utf-8")
    assert 'for dir in "$root"/docs/skills/*/; do' in script
    assert 'cp -r "$dir" "$root/.cline/skills/"' in script
    # the superpowers copy happens first, so a project skill wins a name clash
    assert script.index("superpowers/skills/") < script.index("docs/skills/*/")


def test_project_skills_are_tracked_and_the_installed_copy_is_not():
    def ignored(path: str) -> bool:
        res = subprocess.run(["git", "check-ignore", "-q", path], cwd=ROOT)
        return res.returncode == 0

    assert not ignored("docs/skills/hornflow-ui/SKILL.md")
    assert ignored(".cline/skills/hornflow-ui/SKILL.md")


def test_the_rules_send_ui_work_to_the_installed_skill():
    rules = RULES.read_text(encoding="utf-8").splitlines()
    hits = [ln for ln in rules if ".cline/skills/hornflow-ui/SKILL.md" in ln]
    assert len(hits) == 1, hits
    assert "section 9" in hits[0] and "section 10" in hits[0]


def test_the_installer_is_valid_shell():
    res = subprocess.run(["bash", "-n", str(SCRIPT)], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr


if __name__ == "__main__":
    failures = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("ok  ", name)
            except AssertionError as exc:
                failures += 1
                print("FAIL", name, exc)
    sys.exit(1 if failures else 0)
