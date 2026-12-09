# AI log

Three records in one file: how you used AI, what the critic found, and your examiner practice. Add
rows as you go; the rubric (criterion 5) looks for this file.

## 1. AI use
One row per meaningful use, as the syllabus requires. It also shows which parts you need to be able
to explain at the demo.

| Date | Who | Tool and model | What we asked | What we kept or changed | How we checked it |
|---|---|---|---|---|---|
| 2026-10-20 | Ben Hennig, Bo Wu, Aryan Rath | GitHub Copilot, Auto | Explain pricing.py and the tests | Nothing changed | Read the code and ran pytest |
| 2026-12-09 | Project team | Copilot SDK in VS Code (model not exposed) | Fill in the AI log and include every team member's contributions | Added the team roster, contribution summaries, and own-account commit links to the examiner-practice record | Matched contributions to the README and verified GitHub author accounts and qualifying commits |
| 2026-12-05 | Ben Hennig, Bo Wu, Aryan Rath | Claude Code, Claude Opus 5.5 | Commit the licensed Capital IQ data with an educational-use disclaimer (instructor's written permission) | Un-ignored `data/licensed/`; disclaimer in the folder README, on every page and on CSV downloads; README Data/Tests/Limitations updated (669250b) | pytest 162 passed; app run headless with the disclaimer showing; CSV files searched for emails or account names (none) |
| 2026-12-08 | Ben Hennig, Bo Wu, Aryan Rath | Claude Code, Claude Opus 5.5 | Check and replace the Capital IQ snapshot and FRED files; keep odd curves out | 7 new files replace 5 old ones; Linde, SoftBank and T-Mobile kept in `data/licensed/extra/` (not loaded); tests rewritten for the new files | App parser on every file; scans for blanks, duplicates, inversions and stale quotes; FRED identical to the old file on 38 dates; bootstrap reprices all 273 curves |
| 2026-12-08 | Ben Hennig, Bo Wu, Aryan Rath | Claude Code, Claude Opus 5.5 | Write a prompt for a second AI chat to pull a 3-year history; then check and add it | History file added; history reader takes contract and quote type from the Source line; history matched the snapshots on 268 of 273 company-dates, MRK and BLK differed; team decided to copy MRK from the history and drop two BLK rows (b8198c7) | Rows, tickers, dates against FRED, coupons; history vs snapshots 268/273 identical before the edit, all after; TSLA 3-year hand check |
| 2026-12-08 | Ben Hennig, Bo Wu, Aryan Rath | Claude Code, Claude Opus 5.5 | Review the data chat's Capital IQ findings; fix LUMN losing all its history | Weekend dates and MRK staleness recorded; history skips an unfittable date instead of dropping the company (2d689be) | Model test: kept rows equal the fittable-only history; app test on LUMN; credit-triangle check (2.13% vs app 2.12%) |
| 2026-12-08 | Ben Hennig, Bo Wu, Aryan Rath | Claude Code, Claude Opus 5.5 | Plan, then add stale-quote flags (INTU, MRK, CRM); team chose the windows, 'measure up to last unflagged date', 'keep in averages' | Flags file; reader; history leaves flagged dates out; markers and warnings in Compare (0ed7669). Agent's plan corrected the data chat on CRM's 1Y/3Y and INTU's current quote | Reader tests; window-vs-data test; app test on INTU; credit-triangle checks (INTU 0.15%, CRM 0.37%) |
| 2026-12-08 | Ben Hennig, Bo Wu, Aryan Rath | Claude Code, Claude Opus 5.5 | History chart's date axis showed 'Jan 2027'; check every chart for the same problem | Date axis and the 0-10Y universe charts pinned to the data; labels moved into the margin; one test for every time axis (b159aff) | Headless-browser check of 7 charts x 21 scenarios (3 problems before, 0 after); new test fails on the old code |
| 2026-12-09 | Ben Hennig, Bo Wu, Aryan Rath | Claude Code, Claude Opus 5.5 | Browser-check every interactive element | No app change needed | 46 checks in headless Chromium, 0 failures, no console errors; script-side false alarms traced before fixing |
| 2026-12-09 | Ben Hennig, Bo Wu, Aryan Rath | Claude Code, Claude Opus 5.5 | Examiner practice questions 1-4: the agent drafted model answers (KO 1-year default probability, its check, a changed input, the stale-quote flags) | Used as a study guide: each answerer read the draft, checked its numbers in the app, and answered in their own words | Numbers recomputed from the app's code (e.g. KO 0.19%, 0.38% at a doubled 1Y spread, 0.14%/0.29% at 20%/60% recovery) |
| 2026-12-09 | Ben Hennig, Bo Wu, Aryan Rath | Claude Code, Claude Opus 5.5 | Follow up the examiner's gaps | Boundary-input tests; unclosed bold in the educational notice fixed and tested; README notes on reproducible results, tolerances, checked downloads and the browser check; demo-backup screenshots in `docs/demo/`; README table of what each check establishes; test that every published data file is documented; live app checked in a browser | pytest 183 passed; screenshots reviewed; CI runs for 3da0d97 checked on GitHub |
| 2026-12-09 | Ben Hennig, Bo Wu, Aryan Rath | Claude Code, Claude Opus 5.5 | Fix the gap found while demonstrating the failure case: an excluded main company (CRWV at R = 80%) had no message of its own | Notice where the main company's section would be, with the reason and what to change; app test for CRWV at 80%, BLK on a date with no quote, and fitted KO/CRWV; screenshot `docs/demo/6_main_company_left_out.png` | Test fails without the fix and passes with it; screenshot reviewed; pytest 184 passed |

## 2. Critic review
Run the critic agent in a **new chat session**, before each milestone and before the demo. Log every
finding, including the ones you decide not to fix, and say why. Check each finding yourself: a
second agent's opinion is not proof.

| Date | Commit reviewed | Finding | Severity (high/med/low) | What we did | Test added |
|---|---|---|---|---|---|
| 2026-12-05 | 89bcd0b | S&P 100/history exports omit contract or quote type; peer metrics may mix conventions | high | Kept data in Compare per user choice; added an on-screen warning and labeled missing source terms. Exact fields still need Capital IQ confirmation. | `tests/test_data.py`, `tests/test_app.py` |
| 2026-12-05 | 89bcd0b | Public-hosting permission scope was undocumented | high | User confirmed permission covers hosting and downloads; documented confirmation. Original written permission date/form still needs recording. | None |
| 2026-12-05 | 89bcd0b | Prototype-derived expected values point to untracked files | med | Kept targets as regression checks but labeled them unverified; README now distinguishes them from independent algebra/identity checks. | None |
| 2026-12-05 | 89bcd0b | Main-company/peer persistence had no UI regression test | med | Added Streamlit AppTest coverage for mode persistence and quote warning. | `tests/test_app.py` |
| 2026-12-05 | 89bcd0b | README described a licensed-data notice on every page, but the global notice is general | low | Updated README to match the global and Compare-mode notices. | None |
| 2026-12-05 | 89bcd0b | README contained stale dataset rows and unfilled project fields | low | Removed the absent history-export row, corrected the FRED save date, and made remaining team-owned fields explicit. | None |

## 3. Examiner practice
Before the demo, run the examiner agent with `RUBRIC.md` and paste its report here. Practice scores
do not determine grades.

- Date and commit reviewed: 2026-12-09, commit `3da0d97` (Document QuantLib validation checks)
- Team members (3-5), GitHub usernames, contributions, and own-commit links:

| Student | GitHub username(s) | Main contributions | Own-account commit |
|---|---|---|---|
| Ben Hennig | `benhennig` | Repository setup | [2a6502b — Add CDS pricing app and data pipeline](https://github.com/bowy1/CDS-App-project/commit/2a6502b) |
| Bo Wu | `bowy1`, `bw1umd` | App logic, UI, and compare framework | [93b7127 — Add main company comparison input](https://github.com/bowy1/CDS-App-project/commit/93b7127) |
| Aryan Rath | `arath2802` | QuantLib CDS validation check; CDS scenario analysis accessibility improvements | [b33689c — Add QuantLib CDS validation check](https://github.com/bowy1/CDS-App-project/commit/b33689c) |

- Evidence inspected and evidence it could not see: a shared local page and the repository materials. Public deployment and a full interactive demo were not verified.

| Criterion | Level | Maximum | Awarded | Evidence and next step |
|---|---|---|---|---|
| 1. Finance | 4 | 25 | 25 | Full marks. Keep explaining the risk-neutral meaning and the recovery assumption. |
| 2. Verification | 3 | 25 | 21.25 | Next step: reproducible results, tolerances and boundary/invalid-input tests (done 2026-12-09, see below). |
| 3. Working app | 3 | 10 | 8.5 | Deployment not verified by the examiner. 2026-12-09: live app opened in a headless browser (public, no sign-in); screenshot backup added. Next step: live demo with a changed input and a failure case. |
| 4. Data and privacy | 3 | 10 | 8.5 | Next step: record the check of public outputs and downloads (done 2026-12-09). |
| 5. Agent supervision | 3 | 10 | 8.5 | Next step: log all AI-assisted work (done 2026-12-09) and run a fresh critic review on the current commit. |
| 6. Group presentation and demo (practice) | 3 | 15 | 12.75 | Next step: rehearse a full run-through on the live app, with a changed input shown live. |

| Student | GitHub username | Own-account commit link | Criterion 7 (5 or 0) |
|---|---|---|---|
| Ben Hennig | `benhennig` | [2a6502b — Add CDS pricing app and data pipeline](https://github.com/bowy1/CDS-App-project/commit/2a6502b) | 5 |
| Bo Wu | `bw1umd` | [93b7127 — Add main company comparison input](https://github.com/bowy1/CDS-App-project/commit/93b7127) | 5 |
| Aryan Rath | `arath2802` | [b33689c — Add QuantLib CDS validation check](https://github.com/bowy1/CDS-App-project/commit/b33689c) | 5 |

Shared team score (practice): 84.5 / 95. Criterion 7: 5 each (confirm the commits meet the
Brightspace deadline). Practice total per student: 89.5 / 100. Practice scores are estimates; the
instructor determines grades.

Follow-up on 2026-12-09: boundary-input and notice tests, README notes (reproducible test results
with a CI link, tolerances, checked downloads, browser check), demo-backup screenshots, AI-use rows
above. Also: README table of what each independent check establishes and does not; a test that every
published data file is documented with its terms. Still to do: a fresh critic review on the current commit; a market benchmark if an approved source
exists; rehearse the demo with every member presenting a part.

### Second practice review (2026-12-09, after the follow-up)
Reviewed: the team's answers to five follow-up questions and the workspace evidence for commit
`99796da` (README, tests, AI log, high-recovery screenshot). The examiner did not independently open
the GitHub Actions run.

| Criterion | Level | Maximum | Awarded | Next step given |
|---|---|---|---|---|
| 1. Finance | 4 | 25 | 25 | Note that the 2026-12-06 quote is the prior business day's close. |
| 2. Verification | 4 | 25 | 25 | No independent market benchmark for KO yet; the synthetic QuantLib check does not validate its quote. |
| 3. Working app | 3 | 10 | 8.5 | Excluded main company (CRWV at R = 80%) has no message of its own. |
| 4. Data and privacy | 4 | 10 | 10 | Keep permission scope and output checks current at each data refresh. |
| 5. Agent supervision | 3 | 10 | 8.5 | Run and record a fresh critic review; current critic findings predate the latest changes. |
| 6. Group presentation and demo (practice) | 4 | 15 | 15 | Reproduce the explanations in the formal demo with live outputs. |

Shared team subtotal (practice): 92 / 95; criterion 7: 5 each, so 97 / 100 per student if the
commits meet the Brightspace deadline (92 if not). Practice estimates only; the instructor grades.

Follow-up after the second review: the excluded-main-company notice is added and tested (see the
AI-use row above; screenshot `docs/demo/6_main_company_left_out.png`). Still to do: a fresh critic
review on the current commit; a market benchmark if an approved source exists.

### Third practice review (2026-12-09)
Reviewed: the team's answers to five fresh questions and the workspace containing commit `99796da`
plus the then-uncommitted excluded-main-company fix, which was pushed afterwards as commit `4efd554`
(test rerun before the push: 184 passed). Version note: `3da0d97` is the commit of the first review;
the second review saw `99796da` plus the local fix; this third review's evidence is `4efd554`.

| Criterion | Level | Maximum | Awarded | Basis / next step given |
|---|---|---|---|---|
| 1. Finance | 4 | 25 | 25 | Risk-neutral probability, spread, recovery and quote date explained accurately. |
| 2. Verification | 4 | 25 | 25 | QuantLib check, conventions and limits explained; tests, tolerances and CI results reproducible. No independent market benchmark for KO. |
| 3. Working app | 4 | 10 | 10 | Excluded curves handled with warnings; CRWV-specific notice and test close the earlier gap. Next: push the fix (done, `4efd554`). |
| 4. Data and privacy | 4 | 10 | 10 | Published CSVs and terms documented and tested; public notices and downloads checked by hand (not CI-enforced). |
| 5. Agent supervision | 3 | 10 | 8.5 | Next: run a fresh critic review on the latest pushed commit and record responses. |
| 6. Group presentation and demo (practice) | 4 | 15 | 15 | All three members explained the calculation, check, changed input and failure, limitations and decisions (practice, not the formal demo). |

Shared team score (practice): 93.5 / 95; criterion 7: 5 each, so 98.5 / 100 per student if the
commits meet the Brightspace deadline. Practice estimates only; the instructor grades.
Still to do: a fresh critic review on commit `4efd554` or later, logged in section 2.

Use the level conversion in `RUBRIC.md`. Mark evidence the examiner could not see "not assessed",
and report a complete total only when every criterion is assessed.
