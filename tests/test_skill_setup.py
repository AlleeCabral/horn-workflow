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


VENDOR = ROOT / "docs" / "skills" / "vendor"


def test_the_vendored_skills_carry_their_source_and_licence():
    """Task 0.8: exact commits, MIT licences, and the source on the first line."""
    expected = {
        "ponytail": ("https://github.com/DietrichGebert/ponytail",
                     "ebd8654c2c627f721eb8f9c0d1bd4090a29f9e10"),
        "thermo-nuclear-code-quality-review": (
            "https://github.com/cursor/plugins",
            "43fc4fd50d73f4f32cca95cf8563a4c7b24b80c9"),
    }
    for name, (url, commit) in expected.items():
        folder = VENDOR / name
        first = (folder / "README.md").read_text(encoding="utf-8").splitlines()[0]
        assert url in first and commit in first, first
        licence = (folder / "LICENSE").read_text(encoding="utf-8")
        assert licence.startswith("MIT License"), name
    assert (VENDOR / "ponytail" / "ponytail" / "SKILL.md").is_file()
    assert (VENDOR / "ponytail" / "ponytail-review" / "SKILL.md").is_file()
    assert (VENDOR / "thermo-nuclear-code-quality-review" / "SKILL.md").is_file()


def test_the_installer_installs_the_vendored_skills():
    script = SCRIPT.read_text(encoding="utf-8")
    assert 'docs/skills/vendor/*/*/' in script
    assert '[ -f "${dir}SKILL.md" ]' in script
    assert 'case "$(basename "$dir")" in vendor) continue ;; esac' in script
    for name in ("ponytail", "ponytail-review",
                 "thermo-nuclear-code-quality-review"):
        assert (VENDOR / name / "SKILL.md").is_file() or any(
            (VENDOR / other / name / "SKILL.md").is_file()
            for other in ("ponytail", "thermo-nuclear-code-quality-review"))


def test_the_rules_name_the_three_skills():
    rules = RULES.read_text(encoding="utf-8")
    assert ".cline/skills/ponytail/SKILL.md` at level lite" in rules
    assert ".cline/skills/ponytail-review/SKILL.md" in rules
    assert ".cline/skills/thermo-nuclear-code-quality-review/SKILL.md" in rules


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
