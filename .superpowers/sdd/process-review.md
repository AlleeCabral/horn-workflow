# Process review before Phase 2

Evidence: `git log` on main since 2026-11-26, both phase ledgers (83 rulings and the
batch verdicts), the merge and branch timestamps, and the diff sizes. The numbers are
what the repository says, not an impression.

## The five time sinks

1. **Every batch needed a fix round: 8 of 8.** Phase 0: 8 code PRs came back Changes
   requested, 29 findings. Phase 1 batch B: 4 of 4, with 26 findings (8, 6, 5, 7) and a
   re-review. That batch cost 60 minutes from the last PR opened (17:21) to the last
   merge (18:21) for 4 tasks: 11 minutes per task, all of it after the author believed
   the work was done.
2. **Tests were checked for passing, never for failing.** 6 findings are tests that
   cannot fail: a plan test that never reached its failure (rulings 34, 40), a
   nondeterministic one (ruling 50), `logs.jsonl` matching a temp path (HORN-44), a DOM
   selector that matched nothing so every assertion read the whole page, two runs
   ordered by a random id (HORN-78, red CI on 3.10 for a docs PR).
3. **The process documents are write-only.** Six tracked files claimed `147/147` while
   the suite had been at 152 since Task 11. `.github/workflows/checks.yml` does not
   exist; the file is `ci.yml`, and two ledger entries cite it. The Phase 0 ledger
   exists twice, 983 tracked lines and 957 local, and the copies already disagree on
   three status rows. `history.md` stopped at 2026-10-05 and still opened with CURRENT
   STATE. A fresh task reads about 3,500 lines before its first line of code; the last
   one reached about 190k tokens.
4. **A five minute suite in the red/green loop.** 538 to 553 tests: 300 s to 305 s
   serial, and 67 s to 247 s with pytest-xdist on 8 workers over four runs. The spread is
   the point: 47 rendered-DOM tests launch a browser each and the number follows how busy
   the machine is. The rule said "run only the tests you touched" and gave no way to know
   which those are, so the loop ran the whole thing.
5. **Work on the wrong branch, and under the wrong key.** Task 15 was built on
   `feat/HORN-29-...` while its issue was HORN-48: four Jira transitions and a comment
   trail to unwind (ruling 83). #32, #33 and #34 each had to merge the previous PR's
   commits (3 merges), and the verdict fix for #28 became a separate PR (#36).

## The five recurring finding classes

| class | count | example |
|---|---|---|
| the page derives a field the model owns, or misses one it emits | 11 | `outcome.verdict` never existed, so the button never appeared |
| a test that cannot fail, or asserts on another target | 9 | `_rendered_pane` required a pattern the page never wrote |
| text, units and honesty wording | 9 | an infeasible corner printed as a recommendation; `0 mm FIXED`; rms read as peak |
| stale state after a change | 6 | a superseded preview answer repainting the panel |
| durability and locking | 6 | a driver copy without the executable bit; matplotlib process-global |
| just outside the top five: wrong key or moved path | 5 | HORN-29 for HORN-48; `checks.yml` |

36 of the 59 findings are in the first five; the rest are one-offs (physics, dead
routes, duplicated fixtures).

## The changes, and what each is worth

| change | findings it prevents | minutes per task |
|---|---|---|
| `tools/revert_proof.py` before the push | a test that cannot fail (9) | 4 |
| `tools/preflight.py` in `tools/check.sh` | moved path, stale count, dash, absolute path, pyplot, colour (10) | 2 |
| `.githooks/commit-msg` | the wrong HORN key (5) | 1 |
| `tools/check.sh --fast` | 304 s per loop run | 2 |
| Jira plus a 30 line `HANDOFF.md`; the rest archived | reading 3,500 lines of partly stale state | 2 |

That is about 11 minutes per task: a batch of four gets back roughly three quarters of
an hour, and most of it comes before the reviewer sees anything.

## Decided NOT to change

- **pytest-xdist in CI.** Four parallel runs on the same 8 cores gave 67 s to 247 s
  against 300 s to 305 s serial: the 47 timing-based DOM tests launch a browser each, so
  the number tracks the machine and a 2-core runner would gain less and flake more
  (HORN-76). The numbers are in `tools/check.sh` so the next review need not repeat the
  measurement.
- **A project skill instead of rules text.** `.cline/` is gitignored, so a skill there
  cannot be reviewed with the rule it replaces. The mechanical rules became scripts.
- **The Superpowers skills.** Upstream, refreshed by `tools/setup_cline_superpowers.sh`.
- **Deleting the tracked Phase 0 ledger.** It is a closed phase's record. The rule now
  says a ledger is local while the phase is open and archived when it closes, so there
  is one live copy instead of two.
- **The audit and the plans.** Frozen history: their counts stay as written, which is
  why the preflight count rule only reads the live process documents.

`.clinerules`: 81 lines before, 56 after; the detail that grew is now in scripts.
