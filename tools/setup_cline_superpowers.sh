#!/usr/bin/env bash
# Install or refresh the Superpowers skills for Cline in this project.
# Skills are third-party (github.com/obra/superpowers) and are not committed:
# .cline/skills/ is gitignored, and this script recreates it.
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

git clone --depth 1 https://github.com/obra/superpowers.git "$tmp/superpowers"
mkdir -p "$root/.cline/skills"
cp -r "$tmp/superpowers/skills/"* "$root/.cline/skills/"
git -C "$tmp/superpowers" rev-parse --short HEAD > "$root/.cline/skills/.superpowers-version"

# Project skills live in docs/skills/<name>/SKILL.md and are copied on top, so a
# name clash loses to the project's own copy.  `vendor/` holds third-party skills,
# each with its licence and its source commit in the folder's README.
for dir in "$root"/docs/skills/*/; do
  [ -d "$dir" ] || continue
  case "$(basename "$dir")" in vendor) continue ;; esac
  cp -r "$dir" "$root/.cline/skills/"
done

# Vendored skills: one level (thermo-nuclear) or two (ponytail keeps its two skill
# folders).  Only a folder that actually holds a SKILL.md is installed.
for dir in "$root"/docs/skills/vendor/*/ "$root"/docs/skills/vendor/*/*/; do
  [ -f "${dir}SKILL.md" ] || continue
  cp -r "$dir" "$root/.cline/skills/"
done

echo "Installed skills:"
ls -1 "$root/.cline/skills"
echo "superpowers commit: $(cat "$root/.cline/skills/.superpowers-version")"
