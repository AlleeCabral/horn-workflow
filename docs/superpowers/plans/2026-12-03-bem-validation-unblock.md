# BEM Validation Unblock Implementation Plan

Goal: finish the HORN-142 validation that the 120-minute GitHub limit stopped: every BEM number
measured on GitHub, from a known commit, with one source, and a verdict that follows the D1 rules.

Architecture: the solver fix (solid plug, DP0, quadrature 8) lands on its own issue. Long
measurements become a matrix of short GitHub jobs, one per frequency, with a collect job that fits
peaks and judges only when every point exists. Each solve logs its unknown count and linear method.

Spec: ADR-0018 (D1 as amended: exact oracles, model check 1-D against 3-D within 3 dB, AKABAK as
cross-check only) and the Part 3 items of the three-part prompt.

State at the start (from the last run): main green at f22fc32; #121 open with test and proof green
on run 46941339646. Pipe 55.01 Hz (12 x 16) and 54.88 Hz (20 x 32) on commit bb6e2ca, source not
stated. Convergence run 46935240873: -0.72, -0.59, -0.28 dB at 5 152 / 10 304 / 20 608 elements.
3-D stage run 46935242310: ground against free 4.04 dB mean, 8.94 dB worst; 3-D ground 2.71 dB above
1-D on average, worst 15.21 dB. Runs 46935237984 (pipe 32 x 64) and 46935239363 (D1, 24
frequencies) stopped at the 120-minute limit without a summary.

Owner change, 2026-12-03: the `d1` case (3-D against AKABAK) is dropped from this run. AKABAK waits
for HORN-140 (`Rad1_23Sept26` was rejected as the reference in ADR-0018's triangulation), so no
AKABAK comparison enters this validation. `model-check`, `walls-120`, `walls-160` and `ground-3.8`
stay: they compare 3-D with 1-D, or 3-D with 3-D, on the 24 reference frequencies. In ADR-0018 the
old AKABAK rows keep their place, marked "cross-check, reference model disputed, see HORN-140".

Decisions
1. The fix lands now, the validation stays open: new Jira issue under HORN-7 "BEM solver: solid
   plug, DP0, quadrature 8"; PR #121 retitled to it and merged when test and proof are green.
   HORN-142 stays open for the validation only.
2. One source per number: every BEM number in ADR-0018, the final review prompt and HANDOFF.md
   carries "run <id>" or "laptop" plus a commit SHA. The three documents agree.
3. Unvalidated numbers say so: the 3.8 numbers read "measured on <sha>, not validated" until the
   Task 4 verdict. Never "the corrected 3.8 conclusion" before that.
4. Two checks, two names. The convergence numbers (-0.72, -0.59, -0.28 dB) are a mesh convergence
   result: the solver against itself. The D1 model check is the 24-frequency comparison of 1-D
   against 3-D, free-standing, every frequency within 3 dB, reported as a per-frequency table with
   the worst value. Only the model check enters the verdict.
5. The time limit is a setting: timeout-minutes 350 per job (hosted maximum 360). Long measurements
   run as a matrix, one frequency per job.
6. Dense LU as far as memory allows: the public-repo ubuntu-latest runner has 16 GB. A dense
   complex matrix needs 16 n^2 bytes and the solve holds about two copies, so
   LU_MAX_UNKNOWNS = min(20000, floor(sqrt(0.4 * mem_bytes / 16))), memory read from the machine.
   GMRES above that, and the log says so.
7. No tolerance changes: pipe band 3 percent around 53.96 Hz; model check 3 dB per frequency; the
   AKABAK table is a cross-check, never a gate.

Review Focus
1. A matrix job fails or is cancelled (out of memory shows as cancelled): collect refuses to fit or
   judge with a missing point and names the missing frequencies.
2. Matrix jobs measured different commits: collect refuses and names both SHAs.
3. The |Z| maximum sits on the first or last sweep frequency: collect reports "peak at the sweep
   edge, widen the window" instead of a number.
4. GMRES used silently near resonance: every solve logs "bempp: <n> unknowns, <method>" and the
   summary carries both per frequency.
5. A document quotes a number without a source, or calls the convergence result the model check: a
   test scans the ADR-0018 tables.

Task 0: Which commit the earlier runs measured
For runs 46935240873 and 46935242310, download the artifacts (gh run download <id>) and show
measured_sha from each summary.json. If it is missing, or it is not a commit that contains the
solid-plug fix (check with git merge-base --is-ancestor <fix commit> <sha>), mark that run's numbers
superseded and rerun its case in Task 4. Write the answer into the run file before Task 1.

Result: both summaries carry measured_sha bb6e2ca42e324721aab2a621ffa6171d7507be39, and
`git merge-base --is-ancestor fe13cdc bb6e2ca` holds, so both runs measured a commit that contains
the solid-plug fix and neither number is superseded.

Task 1: Records with one source
Files: docs/adr.md (ADR-0018 tables), .superpowers/sdd/three-part-run/final-review-prompt.md,
HANDOFF.md. Test: tests/test_adr_bem_sources.py.
Tests:
- test_every_bem_row_names_its_source_and_commit: parse the tables between "## ADR-0018" and the
  next "## ADR-"; every row containing " Hz" or " dB" has a source column matching
  ^(run \d+|laptop)$ and a commit column matching ^[0-9a-f]{7,40}$; rows marked superseded are
  skipped.
- test_convergence_is_not_called_the_model_check: within ADR-0018, no line contains both "model
  check" and any of "-0.72", "-0.59", "-0.28".
Then add the columns. 54.88 Hz and 55.01 Hz: state where they were measured (shell history,
/tmp/hfl logs); if that cannot be shown, mark them superseded and remeasure in Task 4. Relabel the
convergence numbers "mesh convergence" and the 3.8 numbers per Decision 3 in ADR-0018, the review
prompt and HANDOFF.md.
Commit: HORN-142 docs(adr): one source and one commit per BEM number

Task 2: Matrix jobs and a strict collect
Files: .github/workflows/bem.yml, tools/events/bem_job.py, tools/task (remote). Test:
tests/test_bem_job.py.
- bem_job.main("point", out_dir, case=<str>, frequency=<float>) writes
  <out_dir>/<case>/<frequency>.json with case, frequency, z_re, z_im, p_re, p_im, unknowns, method,
  seconds, measured_sha (and for model-check also the 1-D values at that frequency).
- bem_job.main("collect", out_dir, case=<str>) reads every point of the case and writes summary.json
  and summary.md, or exits 2 with the reason.
- Cases: pipe-20x32, pipe-32x64 (52 to 56 Hz, 0.25 Hz steps); model-check (the 24 reference
  frequencies, free-standing, 3-D with the 1-D model read alongside; summary is a per-frequency dB
  table, the worst value and the verdict against 3 dB per frequency); walls-120, walls-160 (the 24
  reference frequencies at those acoustic walls); ground-3.8 (the 24 reference frequencies, ground
  and free, with 1-D alongside).
- bem.yml: job plan prints the case's frequency list as a JSON matrix; job solve runs one point per
  entry (max-parallel 20, timeout-minutes 350, fail-fast false); job collect downloads all point
  artifacts and runs collect.
- tools/task remote <case> --ref <branch> dispatches with gh workflow run bem.yml --ref <branch>
  -f case=<case>.
- The pipe command returns to its own meaning, and irregular is again the irregular-frequency probe
  (HORN-124).
Tests: test_collect_refuses_a_missing_point; test_collect_refuses_mixed_commits;
test_collect_refuses_a_peak_at_the_sweep_edge; test_collect_fits_the_pipe_peak (synthetic parabola
peaking at 54.10 Hz, peak_hz within 0.01); test_model_check_fails_on_one_frequency_over_3_db (23
points at 1 dB and one at 3.5 dB give verdict fail and name that frequency);
test_the_workflow_has_plan_solve_collect_and_a_350_minute_limit;
test_remote_dispatches_from_the_requested_ref.
Commit: HORN-142 feat(bem): one job per frequency, and a collect that refuses gaps

Task 3: Linear method from the machine's memory
Files: hornflow/physics/solvers/bempp.py, the existing adapter test file.
lu_max_unknowns(mem_bytes: int) -> int = min(20000, floor(sqrt(0.4 * mem_bytes / 16)));
solve_strategy(n, mem_bytes=None) -> "dense LU" or "GMRES", with mem_bytes from
os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") when None. Every solve prints
"bempp: <n> unknowns, <method>".
Tests: test_lu_limit_on_a_16_gb_runner (16 * 2**30 gives 20000); test_lu_limit_on_an_8_gb_laptop
(8 * 2**30 gives 14654); test_strategy_switches_above_the_limit.
Put the DP0 unknown counts of the 20 x 32 and 32 x 64 pipe meshes in the commit message.
Commit: HORN-142 feat(bem): dense LU up to what the machine can hold

Task 4: Land the fix, then measure
1. Create the new Jira issue (Decision 1), retitle #121, ship, land when test and proof are green.
   Tasks 1 to 3 ride on #121 or on a follow-up PR, whichever is simpler.
2. From main, run with tools/task remote, one case at a time: pipe-20x32, pipe-32x64, model-check,
   walls-120, walls-160, ground-3.8 (plus any case Task 0 marked superseded).
3. Write each summary into ADR-0018 with run id and commit. For the 3.8 ground case, name the
   frequency where 3-D is furthest above 1-D (it was 15.21 dB) and state whether it lies near a
   resonance of the bend (compare with the 1-D impedance peaks). Record it; do not explain it away.
4. Verdict. If both pipe levels are within 3 percent of 53.96 Hz AND the model-check case is within
   3 dB at every one of the 24 frequencies: badge "3-D BEM" (validated per D1 as amended), HORN-142
   Done, and the 3.8 conclusion is the measured ground-3.8 value, whatever it is. Otherwise: record
   the numbers, tools/task park HORN-142, keep "3-D BEM, not validated", and STOP. Never loosen a
   tolerance.
5. Rerun the field map and the event figures only on the success branch.

Task 5: END
tools/task doctor; CI green on main (quote the run id). Update
.superpowers/sdd/three-part-run/final-review-prompt.md: the new PRs, the ADR-0018 tables as written
(with source and commit per row), the model-check table per frequency, the verdict, what is parked,
and the click-through checklist (including "Run 3-D check"). HANDOFF.md at most 30 lines. Print the
final review prompt in full in your last message, then report in at most 10 lines.
