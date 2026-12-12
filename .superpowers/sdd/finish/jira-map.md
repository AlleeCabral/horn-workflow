# Every open HORN issue, sorted, 2026-12-12

Read with `project = HORN AND statusCategory != Done ORDER BY key` on 2026-12-12: 16 issues,
epics included, every one below. HORN-244 was closed on the owner's instruction after reading;
HORN-248 and HORN-249 were split out of HORN-247 so that each pull request names a ticket it
can close. Group 1 closes in Jira with the pull request that did the work, group 2 is built
in this round, group 3 waits for the owner's ruling, group 4 stays open on purpose.

| Issue | Status read | Group | What happens, and where |
|---|---|---|---|
| HORN-244 Viewer: the bend editor belongs to folded designs only | To Do | 1 already done | Done by #231 (HORN-221): `bend.js` renders the bar, panel, side picture and caption for `design.kind == fold` only. Closed in Jira with a comment naming #231. |
| HORN-238 UI: Build tab leftovers | To Do | 1 already done | All four items are on main and were checked on 2026-12-12: the test lap sits after Cut boards and before Mouth size (#229), one latch pull reads 12 N everywhere, the `estimate` badge measures 70 px against a 940 px card, and the Throat label test holds 4.5 to 1. Closed in Jira with a comment naming #229 and #232. |
| HORN-248 The Build, joint and Viewer leftovers (split from HORN-247) | To Do | 2 build now | Show files toggle, larger joint drawing, straps and cauls visible in 3-D, click a section to select, "Open joint J5 (S4 to S5)". PR A. |
| HORN-249 Diary: the timeline is missing the open run | To Do | 2 build now | The open run becomes the first row of the timeline. PR B. |
| HORN-217 Remove the manual AKABAK import from the app | To Do | 3 needs a ruling | Decided on 2026-12-10, but the 3-D evidence path has moved since: the manual block still feeds the Workflow bands, the next action, the Diary badges and the comparison evidence. Question: do I take the whole removal, rewiring that evidence to the headless check, as the next batch, or strip only the Workflow buttons and the API routes and leave the stored block read as it is? |
| HORN-68 BEM provenance: preset the Graph_Group, check the microphone distance | To Do | 3 needs a ruling | The recipe half is small; the distance half is not. The reference exports carry `z=2.499 m` and the runs state 1.0 m, so a check would refuse every fixture in `tests/fixtures/bem_export`. Question: when the export's microphone distance differs from the run's, do I refuse the comparison, rescale the curve, or record it as a warning? |
| HORN-247 Bench and Diary rebuilt to mockups 01 and 04 | To Do | 3 needs a ruling | A redesign, not a fix: the mockups draw five cards on the Bench and four on the Diary, the app draws one and two, and two cards (Your amplifier, Why the run was chosen) have no view-model block today. Question: do I start the rebuild as its own batch, or only the differences you named? |
| HORN-47 Driver has no thermal rating | To Do | 3 needs a ruling | Needs a rating for the driver before any test can hold it. Question: which thermal rating (Pe) and derivation do I store for the JBL 1200B? |
| HORN-124 Phase 3 task 3.7: irregular-frequency probe | To Do | 3 needs a ruling | The suite has no BEM solve today and this adds a 3-frequency one. Question: is a few more minutes of CI per run acceptable for that probe? |
| HORN-140 AKABAK reference set-up: re-run with the full model | To Do | 3 needs a ruling | Needs AKABAK itself, and ADR-0018 made it a cross-check, not the gate. Question: do you re-run it, or do I close it as superseded? |
| HORN-153 1-D model: curved wavefronts and a free-standing mouth load | To Do | 3 needs a ruling | Research on the 1-D mouth load to bring it within 3 dB of the 3-D model. Question: how much of the next batch do you want to spend on it? |
| HORN-167 Phase 4 backlog: variant comparison view | To Do | 3 needs a ruling | Its own text says build only if the prototype shows it is needed. Question: has the prototype shown that it is? |
| HORN-169 Phase 4 backlog: outdoor checklist and event pages | To Do | 3 needs a ruling | Same condition as HORN-167. Question: build it, or keep it on the shelf? |
| HORN-208 sensitivity: stored mouth area 2.66 / 0.96 m2 against the factors 1.15 / 0.85 | To Do | 3 needs a ruling | Two numbers disagree and a fix stores different numbers in every future run. Question: which is right, the areas the sensitivity run stores or the factors? |
| HORN-213 Question: can the sealed 28 L chassis take a port? | To Do | 3 needs a ruling | The issue is the question. Question: is a ported rear chamber allowed as a design option in the Phase 8 comparison? |
| HORN-11 Phase 7: Nothing to install | To Do | 4 leave open | Deferred by the owner; To Do on purpose. |
| HORN-10 Phase 6: Consolidation and docs | In Progress | 4 leave open | Its last open child is HORN-208, which waits on your ruling. It closes when that one does. |
| HORN-203 Phase 8: Build and sound | To Do | 4 leave open | Epic container with no work of its own; it closes when its children close. |

Counts: group 1 = 2 (HORN-244, HORN-238), group 2 = 2 (HORN-248, HORN-249), group 3 = 11
(HORN-247, HORN-47, HORN-124, HORN-140, HORN-153, HORN-167, HORN-169, HORN-208, HORN-213,
HORN-217, HORN-68), group 4 = 3 (HORN-11, HORN-10, HORN-203). Total 18 rows for the 16 open
issues plus the two split out of HORN-247 today. HORN-217 and HORN-68 moved from group 2 to
group 3 while the round was built: the evidence path and the reference exports turned the two
short changes into scope questions (see their rows).
