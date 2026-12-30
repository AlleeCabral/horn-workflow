# HornFlow

HornFlow designs bass horns. You give it a driver and a size budget, and it works
out the horn shape, simulates what that shape will do, and says how much each
number can be trusted. It then writes the report, the 3-D view and the build files.

It is a Python tool with a local web page, it runs on your machine and offline,
and every run stays in its own folder that you can read, copy or archive.

![The Bench tab in the local app](docs/ui/bench-1440px.png)
![The Diary tab in the local app](docs/ui/diary-1440px.png)

*The Bench and Diary tabs, served by `python3 -m hornflow.app` and styled from
`docs/ui/mockups/`, at 1440 px. HornFlow is a desktop tool (D12): 1280, 1440 and
1920 px are the widths it is designed, tested and shot at.*

## Start here

```bash
git clone https://github.com/AlleeCabral/horn-workflow.git
cd horn-workflow
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt -r requirements-dev.txt
python3 -m hornflow.app
```

The app prints the address it serves (default `http://127.0.0.1:8765`) and the run
it opened. It is a desk tool: no network beyond `127.0.0.1` (D11). The header
names the design the app is showing: `Design: straight` until you save a fold
(ADR-0019). Six tabs, in the order the app shows them:

- **Bench**: sliders that preview a change live, with the level chart and the cone travel; save a variant as a new run.
- **Viewer**: the design's drawing and its 3-D scene; edit the bend path and save a fold candidate.
- **Workflow**: the brief, the nine stages, and what is still missing.
- **Diary**: every run, the input diff between two runs, curves overlaid, notes.
- **Build**: the cut list and the portable pieces, and the mouth size decision.
- **Sound**: what the model says about the level, the ground, the field and the event.

For an existing run, Bench opens first. Adjust a control to compare its quick 1-D
preview with the saved reference, then optionally name and save the variant.
Use the run picker to reopen it, and Diary to compare two saved runs. Level and
travel curves show their drive conditions; an incompatible frequency grid is not
overlaid. These previews are models, not measurements or 3-D validation.

The **Tutorial** button in the header (or `?tour=1` on the address) walks a fresh
project from an empty brief to the comparison in eighteen numbered steps. It
fills the brief for a speaker that is not in the driver library (a B&C 18TBW100
from its data sheet: Fs 35 Hz, Qes 0.41, Qms 8, Vas 175 L, Sd 1210 cm2, Re 5.3
ohm, Xmax 12 mm), freezes it (throat 395 mm, cut-off 50.7 Hz, length 1600 mm,
mouth 2.39 m2), runs the horn, tunes a second cut-off on the Bench (40 Hz, a
1.28 m2 mouth; 63.2 kg against 74.8 kg and 1636 mm against 1993 mm outside) and
saves it as its own run, opens the Diary comparison, and ends at the Sound tab's
3-D check. The 395 mm throat is wider than the 256 mm print bed, so the run
skips the printed-ring (portable/skeleton) build with a stored warning ("make
this part from plywood") and completes with the additive and plywood variants;
the summary band and the report print that warning. Each step rings the control
it is about and does what its text says when you press Next. The 3-D step starts
the shipped HORN example (`params/horn_jbl_1200b.yaml`) because the 3-D check in
CI can only build a design that is committed in the repository, and a
brief-frozen horn lives in `.hornflow/`.

Run a design from the command line with
`python3 run_pipeline.py params/horn_jbl_1200b.yaml --out runs`, and check the
repository with `tools/check.sh`. The `hornflow.cli` commands are the same work,
one command per job, and each one calls the function the app calls:

```bash
python3 -m hornflow.cli run params/horn_jbl_1200b.yaml --out runs   # a design
python3 -m hornflow.cli view                    # re-render the UI of the newest run
python3 -m hornflow.cli mouth-ground            # the mouth-ground 3-D check
```

`mouth-ground --state` reads the last check instead of starting one, and the old
bare form (`hornflow.cli params/...`) and the `--emit-ui` flag still work.  The
3-D answer is the headless solve: `--run-3d` asks the pipeline for it.

### Docker, for a colleague without Python

```bash
docker compose pull            # the published image, for colleagues
docker compose build
docker compose up -d app             # the app, http://127.0.0.1:8765
docker compose run --rm check        # the full check, in the same image
```

The image is `python:3.12-slim` with Chromium (for the rendered-DOM tests) and
`requirements-optional.txt`, so the headless BEM tests run instead of skipping.
The app service publishes port 8765 on `127.0.0.1` only.  Inside the container the
app binds `0.0.0.0` (the publish needs it) and trusts the Docker bridge as a peer
(`--trusted-peer 172.16.0.0/12`), so the 3-D check button can start a CI run
through your own `gh` login; `~/.config/gh` is mounted read only and the image
carries the GitHub CLI.  Runs and the brief live in `./runs` and `./.hornflow`,
written as your own user.

Where to read next:

- the design and decisions: [`docs/superpowers/specs/2026-11-26-hornflow-roadmap-design.md`](docs/superpowers/specs/2026-11-26-hornflow-roadmap-design.md);
- the roadmap and every phase plan: [`docs/superpowers/plans/`](docs/superpowers/plans/);
- the run's state file and its migrations: [`docs/schema.md`](docs/schema.md);
- the 3-D check and the headless solve: [`docs/adr.md`](docs/adr.md) (ADR-0018), and
  [`docs/akabak.md`](docs/akabak.md) as the history of the retired cross-check;
- the UI mockups: [`docs/ui/mockups/`](docs/ui/mockups/);
- what sets a bass horn's resonances and its level, in plain words:
  [`docs/theory/horn-resonance-and-level.md`](docs/theory/horn-resonance-and-level.md).

## What you can do today

- describe a design in one text file and see all of it simulated;
- audit the inputs, so an assumed number is never shown as measured;
- simulate the horn in one dimension and compare candidate shapes;
- generate folded variants and check that a fold can be built;
- get a 20 section report, an offline 3-D view, an STL file and panel lists.

## What is coming

| phase | what it adds | status | Jira |
|---|---|---|---|
| 0 | a trustworthy core: one writer for state, a guarded local API, bounded BEM tolerance, corrected physics | done, 2026-11-30 | [HORN-4](https://hornflow.atlassian.net/browse/HORN-4) |
| 1 | a live tuning bench, a design diary, an evidence label on every number | done, 2026-12-01 | [HORN-5](https://hornflow.atlassian.net/browse/HORN-5) |
| 2 | interactive bending of the horn path | live, 2026-12-02 | [HORN-6](https://hornflow.atlassian.net/browse/HORN-6) |
| 3 | headless BEM, so the 3-D check runs without clicking | live (not yet validated: HORN-142) | [HORN-7](https://hornflow.atlassian.net/browse/HORN-7) |
| 4 | build companion and telescoping horn | planned | [HORN-8](https://hornflow.atlassian.net/browse/HORN-8) |
| 5 | measurement loop, so a build can be measured against its model | planned | [HORN-9](https://hornflow.atlassian.net/browse/HORN-9) |
| 6 | consolidation and documentation | planned | [HORN-10](https://hornflow.atlassian.net/browse/HORN-10) |
| 7 | nothing to install | planned | [HORN-11](https://hornflow.atlassian.net/browse/HORN-11) |

Status updated 2026-11-30.

## Quick start

You need Linux or WSL, Python 3.12, and git (decision D13).

```bash
git clone https://github.com/AlleeCabral/horn-workflow.git
cd horn-workflow
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt -r requirements-dev.txt
tools/check.sh
```

`tools/check.sh` runs the physics checks and then the test suite, and exits non zero if
either fails. Here it ends with `theory: 152/152 checks passed` and `check: green`.

Always work inside the activated virtual environment, or call `.venv/bin/python3`
directly: the system Python has no dependencies installed.

Run the shipped example:

```bash
python3 run_pipeline.py params/horn_jbl_1200b.yaml --out runs
```

That prints one line per stage and creates `runs/<run_id>/`. The two files to open
are `runs/<run_id>/deliverables/report.md` (the report) and
`runs/<run_id>/deliverables/viewer/viewer.html` (the 3-D view). To open the app on
the newest run:

```bash
python3 -m hornflow.app
```

It prints the address it serves (default `http://127.0.0.1:8765`) and the run it
opened. Stop it with Ctrl-C; the app only answers requests from your own machine.

The 3-D check is optional: the Workflow tab's **Start run** does not solve it.
The Viewer can start a local run with 3-D enabled, and the Sound tab can dispatch a
check to GitHub Actions when configured. A local run can also be requested with
`python3 -m hornflow.cli params/horn_jbl_1200b.yaml --run-3d` or a frozen brief with
`run_3d: yes`.

The separate mouth-ground job is a fixed historical JBL example, not a 3-D
result for the selected design. Older 3-D results without a matching geometry
fingerprint are not attributed to the displayed design. A dispatched result is
merged only when its input and geometry fingerprints and operating conditions match;
the remote workflow must include the same provenance support.

The solver is headless `bempp-cl` (`requirements-optional.txt`); when it is not
installed the run records `skipped` with the install line, and no 3-D number is
printed. Every 3-D figure carries the badge `physics.oracles.badge()` gives it:
"3-D BEM" once every exact oracle in ADR-0018's table passes on a commit behind the
checkout, "3-D BEM, not validated" until then.

## How a design run works

```
definition file  ->  input checks  ->  1-D model  ->  folding  ->  safety gates  ->  report and viewer
```

- **definition file**: the numbers that describe the design, in one file you can edit.
- **input checks**: refuse unknown or impossible values, and mark which numbers are assumed.
- **1-D model**: a fast approximation of the horn and driver across the frequency range.
- **folding**: bend the horn path so it fits the size budget, and reject folds that cannot be built.
- **safety gates**: check the driver travel, the mouth size, how hot the driver gets, and the hard limits.
- **report and viewer**: the report and the 3-D page, both built from the same state file.

Every step is recorded in `runs/<run_id>/state.json`, so a failed step says which one and why.

## Your first own design

Copy the example with `cp params/horn_jbl_1200b.yaml params/my_horn.yaml` and edit the copy.
Six fields are worth changing first:

| field | what it decides |
|---|---|
| `target.f_low` | the lowest frequency the horn must reach, in Hz |
| `target.f_high` | the highest frequency you care about, in Hz |
| `horn.length` | how long the horn path is, in mm, which is your depth budget |
| `horn.throat_diameter` | how wide the opening at the driver is, in mm |
| `horn.profile` | the flare shape: `exponential`, `hyperbolic` or `tractrix` |
| `driver` | the driver file under `params/drivers/` that supplies the data sheet values |

Then run it:

```bash
python3 run_pipeline.py params/my_horn.yaml --out runs
```

If a field name is wrong, the run refuses to start and says where. A real message:

```
error: unknown key 'horn.lenght' (did you mean 'horn.length'?)
```

The word before the suggestion is the field it did not recognize, the word after it is
the one it expects, and a refused definition writes nothing.

## Reading the results

Every number in the report carries an **evidence label**, which says where it came
from. From weakest to strongest:

| badge | meaning | how much to trust it |
|---|---|---|
| estimate | a closed form formula, no simulation | order of magnitude |
| 1-D model | the fast simulation of this project | good for trends and for comparing designs |
| 3-D BEM | the headless mesh solve in this project | closest to reality short of measuring |
| measured | a real measurement you supplied | the truth for that sample |

**Excursion.** The cone has a maximum safe travel, called Xmax. The check predicts how
far the cone moves at the bottom of the range at your amplifier voltage, and compares
that with Xmax at the same convention.

**DSP high-pass.** Below the horn cut-off the driver is unloaded and moves the most, so
HornFlow recommends the lowest Butterworth corner, order 2 or order 4, that keeps
travel inside Xmax at that voltage.

## Where things are

| folder | what is in it |
|---|---|
| `hornflow/` | the code: domain model, physics, folding, workflow, app, viewer |
| `params/` | the example definitions and the driver data sheets under `params/drivers/` |
| `tests/` | the test suite and the fixtures it reads |
| `docs/` | the spec, the plans, the audit, the ADRs and the screenshots |
| `tools/` | `check.sh` (the one check), `shoot_ui.sh` (screenshots) |

- [the design spec](docs/superpowers/specs/2026-11-26-hornflow-roadmap-design.md): what the project is for and the constraints it keeps;
- [the roadmap](docs/superpowers/plans/2026-11-26-hornflow-roadmap.md): all phases and their tasks;
- [the Phase 0 plan](docs/superpowers/plans/2026-11-26-phase0-trustworthy-core.md) and [the Phase 1 plan](docs/superpowers/plans/2026-11-30-phase1-bench-diary-honesty.md): the work, task by task;
- [the audit](docs/audit/2026-11-26-hornflow-audit.md) and [the ADRs](docs/adr.md): every finding with its evidence and status, and every decision with its reason;
- [the UI screenshots](docs/ui/README.md): what the page looks like now;
- [the previous README](docs/archive/README-2026-11.md): the long version this one replaces.

## How we work

`main` is read only. Work on a keyed branch, for example `feat/HORN-55-bench`,
and open a pull request; commit subjects start with the Jira key. Run tests relevant
to the change, review the diff in proportion to its risk, and use the required CI
checks before merging.

The rules live in [`.clinerules/`](.clinerules/), optional Cline skills can be installed
into `.cline/skills/` with `bash tools/setup_cline_superpowers.sh`, and setup guidance is in
[docs/cline/HANDOFF.md](docs/cline/HANDOFF.md) and the conventions in
[CONTRIBUTING.md](CONTRIBUTING.md).

Enable the pre-commit hook once per clone, so a commit on `main` is refused: run
`git config core.hooksPath .githooks`.

The CI rule on `main` lives in [docs/github-ruleset.json](docs/github-ruleset.json):
`tools/task doctor --fix` re-creates it, and `gh api -X DELETE repos/AlleeCabral/horn-workflow/rulesets/<id>` deletes it.

## Glossary

- **AKABAK**: the Windows acoustics program the project once used as a cross-check; it is history now, and the pipeline's 3-D answer comes from `bempp-cl` inside the app or the CLI.
- **BEM**: boundary element method, a 3-D solve of the acoustic field; hornflow runs it headlessly with `bempp-cl` (decision D1), and that solve is the only 3-D evidence.
- **Butterworth**: the standard filter shape the DSP high-pass uses, of order 2 or 4.
- **cut-off frequency (fc)**: below this frequency the horn stops loading the driver and output falls.
- **driver**: the loudspeaker unit itself, before it goes into any box.
- **definition file**: the text file of numbers that describes one design.
- **DSP high-pass**: a filter that removes low frequencies before the amplifier, to protect the driver.
- **evidence label**: the badge on a number saying where it came from, from estimate to measured.
- **excursion**: how far the cone moves, one way, at a given frequency and drive level.
- **folded horn**: a horn whose path is bent back on itself so it fits a smaller box.
- **gate**: an automatic check that must pass before the next step runs.
- **mouth**: the open end of the horn, where the sound leaves.
- **run**: one execution of the pipeline, stored in `runs/<run_id>/` with its own copy of the inputs.
- **STL**: a file format for 3-D printing, one of the build files this project writes.
- **throat**: the narrow end of the horn, at the driver.
- **WSL**: a Linux shell inside Windows; this project needs Linux or WSL.
- **Wine**: a program that runs Windows software on Linux, which is how AKABAK runs here.
- **Xmax**: the maximum cone travel the driver is rated for, one way; peak travel is compared with it.
- **1-D model**: a one dimensional simulation, fast and good for comparison, weaker than a 3-D solve.

## Help and contacts

The issue tracker is the Jira project [HORN](https://hornflow.atlassian.net/browse/HORN).
Report a problem with four things: what you ran, the command output, the run id from
`runs/<run_id>/`, and what you expected instead.
