# Self-build ledger

| Date | Work order | Attempts | Sandbox tests | AI reviewer | Lead review | Merged | Notes |
|---|---|---|---|---|---|---|---|
| 2026-12-22 | K0 params, K1 sim6 | — | — | — | done | yes | written by codex (external), before the self-build rule |
| 2026-12-22 | WO1 mixer (whole) | 1 round, 3 model calls | FAIL (NameError) | REJECT | too large: undefined table, rotors not paired opposite, yaw sign flipped, garbled pseudo-inverse | no | split into WO1a–WO1d; first run was single-round (no feedback loop yet) |
| 2026-12-22 | WO1a | 1 | FAIL | REJECT | confirmed | no | Interleaved opposite rotors instead of placing them half a turn apart in the list. |
| 2026-12-22 | WO1a | 2 | PASS | APPROVE | accepted | yes | Corrected indexing. Local exam, Ruff and strict mypy passed. |
| 2026-12-22 | WO1b | 1 | FAIL | REJECT | confirmed | no | Added vehicle JSON files and omitted mixer.py. |
| 2026-12-22 | WO1b | 2 | FAIL | REJECT | confirmed | no | Omitted arm length in rotor_positions and built one row per rotor. |
| 2026-12-22 | WO1b | 3 | FAIL | REJECT | confirmed shape failure | no | Fixed arm length despite stale reviewer finding. Still n×4. Split into WO1b1 and WO1b2. |
| 2026-12-22 | WO1b1 | 1 | FAIL | REJECT | confirmed | no | Imported nonexistent fc.aircraft.Aircraft. |
| 2026-12-22 | WO1b1 | 2 | PASS | APPROVE | accepted | yes | Correct coefficients. Exam, Ruff and strict mypy passed. Docstring units and spin description queued for WO1b2. |
| 2026-12-22 | WO1b2 | 1 | FAIL | REJECT | confirmed | no | Undefined N, deleted rotor_column, returned an empty list. |
| 2026-12-22 | WO1b2 | 2 | PASS | APPROVE | accepted | yes | Correct 4×n matrix. Local exams, Ruff and strict mypy passed. Earlier docstring debt remains. |
| 2026-12-22 | WO1c | 1 | PASS | APPROVE | rejected | no | Local exam and mypy passed but zero matrix raised ZeroDivisionError. Ruff F401 twice. Added regression for WO1c1. |
| 2026-12-22 | WO1c1 | 1 | FAIL | REJECT | confirmed | no | Interleaved zeros before appending identity, returning zero for a 1×1 inverse. |
| 2026-12-22 | WO1c1 | 2 | PASS | APPROVE | accepted | yes | Strengthened exam and Ruff passed. Accepted strict mypy debt (5 errors from row reused as index). |
| 2026-12-22 | WO1d | 1 | PASS | APPROVE | accepted | yes | Mixer round trips, bounds, regressions, Ruff and strict mypy passed. Includes extra clip helper. |
| 2026-12-22 | WO2 | 1 | PASS | APPROVE | accepted | yes | Exam and strict mypy passed. Accepted Ruff F401 and F541 debt. Integral input unit should read N m. |
| 2026-12-22 | WO3 | 1 | PASS | APPROVE | accepted | yes | Quaternion signs and axes correct. Local exam, Ruff and strict mypy passed. |
| 2026-12-22 | WO4 | 1 | PASS | APPROVE | accepted | yes | Axis gains correct. Accepted demo lint debt (Ruff F401 and mypy unused-ignore). |
| 2026-12-22 | WO5 | 1 | PASS | APPROVE | accepted | yes | Local exam, Ruff and strict mypy passed. |
| 2026-12-22 | WO6 | 1 | FAIL | REJECT | confirmed | no | Clamped increment instead of total integral. |
| 2026-12-22 | WO6 | 2 | PASS | APPROVE | accepted | yes | Local exam, Ruff and strict mypy passed. |
| 2026-12-22 | WO7 | 1 | PASS | APPROVE | accepted | yes | Local exam, Ruff and strict mypy passed. |
| 2026-12-22 | WO8 | 1 | FAIL | REJECT | confirmed | no | Invalid else clause prevented import. |
| 2026-12-22 | WO8 | 2 | FAIL | REJECT | confirmed | no | Syntax fixed. Missing half factor in quaternion update, wrong z signs and normalized cross product. |
| 2026-12-22 | WO8 | 3 | FAIL | REJECT | confirmed | no | Still doubled gyro step and reversed z cross terms. Split into WO8a and WO8b. |
| 2026-12-22 | WO8a | 1 | PASS | APPROVE | accepted | yes | Correct tilt correction. Exam, Ruff and strict mypy passed. |
| 2026-12-22 | WO8b | 1 | PASS | APPROVE | accepted | yes | Passed original convergence and propagation exam, Ruff and strict mypy. |
| 2026-12-22 | WO9 | 1 | PASS | APPROVE | accepted | yes | Local exam, Ruff and strict mypy passed. |
| 2026-12-22 | WO10 | 1 | PASS | APPROVE | accepted | yes | Exam and strict mypy passed. Accepted unused math import (F401) and redundant sanity check. |
| 2026-12-22 | WO11 | 1 | FAIL | REJECT | confirmed | no | Invented extra transitions including NAV to RTL and RTL to DISARMED. |
| 2026-12-22 | WO11 | 2 | FAIL | REJECT | confirmed | no | Repeated extra edges including MISSION to NAV despite rejection. |
| 2026-12-22 | WO11 | 3 | FAIL | REJECT | confirmed | no | Still allowed RTL to DISARMED. Split into table WO11a and lookup WO11b. |
| 2026-12-22 | WO11a | 1 | PASS | APPROVE | accepted | yes | All 17 edges correct. Exam, Ruff and strict mypy passed. |
| 2026-12-22 | WO11b | 1 | FAIL | REJECT | confirmed | no | Unclosed __all__ list caused SyntaxError. |
| 2026-12-22 | WO11b | 2 | PASS | APPROVE | accepted | yes | Exhaustive mode exam, Ruff and strict mypy passed. |
| 2026-12-22 | WO12 | 1 | PASS | APPROVE | accepted | yes | Local exam, Ruff and strict mypy passed. |
| 2026-12-22 | WO13 | 1 | PASS | APPROVE | rejected | no | Both vehicles passed, Ruff and mypy clean. Unrequested three-decimal rounding erased small commands. Added WO13a regression. |
| 2026-12-22 | WO13a | 1 | PASS | APPROVE | accepted | yes | Full precision. Both vehicles held within 0.208 m and 0.111 m/s over final 3 s. Exam, Ruff and strict mypy passed. |
| 2026-12-22 | S2 Ruff | — | — | — | inspected diff | yes | tool-applied with Ruff 0.11.13, restricted to F401 (attitude_p, horizontal, rate) and F541 (rate). |
| 2026-12-22 | WO14-lint-debt | 1 | FAIL | REJECT | confirmed | no | Changed the column loop, left attitude_p untouched and appended invalid punctuation to linalg.py. Both linters reported the syntax error. |
| 2026-12-22 | WO14-lint-debt | 2 | FAIL | REJECT | confirmed | no | Both exams and Ruff passed. Left all five linalg errors and deleted the attitude demo entry point. Reviewer also cited stale syntax feedback. |
| 2026-12-22 | WO14-lint-debt | 3 | FAIL | REJECT | confirmed | no | Fixed the ignore and extraction loop but left three pivot-search type errors. Split into WO14a and WO14b. |
| 2026-12-22 | WO14a-linalg | 1 | FAIL | REJECT | confirmed | no | Indexed a list with a string and left pivot_row undefined. |
| 2026-12-22 | WO14a-linalg | 2 | FAIL | REJECT | confirmed | no | Only added a final newline. All five mypy errors remained. Reviewer repeated stale runtime findings. |
| 2026-12-22 | WO14a-linalg | 3 | FAIL | REJECT | withheld | no | Exam and mypy passed. Ruff failed allocating memory. Limited worker threads and narrowed scope to the list loops for WO14a1. |
| 2026-12-22 | WO14a1-rows | 1 | PASS | APPROVE | accepted | yes | Local exam, Ruff and strict mypy passed. Rename only, including the equivalent comprehension variable at line 27 outside the requested range. |
| 2026-12-22 | WO14b-attitude | 1 | PASS | APPROVE | accepted | yes | Only removed the unused ignore. Demo output byte-identical. Local exam, Ruff and strict mypy passed. |
| 2026-12-22 | WO15a | 1 | PASS | APPROVE | accepted | yes | Independent mutable vectors and per-controller state. Local isolated exam, Ruff and strict mypy passed. |
| 2026-12-22 | WO15b | 1 | not run | — | no patch | no | First output hit 4096 tokens and failed structured validation. Repair timed out. |
| 2026-12-22 | WO16a | 1 | FAIL | REJECT | confirmed | no | Malformed ARMED branch, imported nonexistent symbols and left waypoint progression incomplete. |
| 2026-12-22 | WO15b | 2 | FAIL | REJECT | confirmed | no | Indexed gyro[3] and bypassed the existing complementary, horizontal and vertical filters. |
| 2026-12-22 | WO16a | 2 | not run | — | no patch | no | Invalid structured output at token limit, then a repair timeout. |
| 2026-12-22 | WO15b | 3 | FAIL | REJECT | confirmed | no | Still replaced complementary with a non-unit quaternion update and ignored GPS/baro corrections. Four F841 findings. Split into WO15b1 and WO15b2. |
| 2026-12-22 | WO16a | 3 | FAIL | REJECT | confirmed | no | Unmatched closing brace prevented import. Split into WO16a1 for the checked mode decision and WO16a2 for waypoint and sensor conditions. |
| 2026-12-22 | WO15c | 1 | FAIL | REJECT | confirmed | no | Invented position_p keywords and tuple return. Sent requested speed to hover_force and nested the thrust_setpoint pair. |
| 2026-12-22 | WO16b | 1 | FAIL | REJECT | confirmed | no | Correct phase labels but imported nonexistent Vec, Quat and Sensors. |
| 2026-12-22 | WO15c | 2 | not run | — | no patch | no | coder_primary timeout. |
| 2026-12-22 | WO16b | 2 | FAIL | REJECT | confirmed | no | Indexed past the last point in HOLD. |
| 2026-12-22 | WO15c | 3 | not run | — | no patch | no | coder_primary timeout. Split into WO15c1 and WO15c2. |
| 2026-12-22 | WO16b | 3 | PASS | APPROVE | accepted | yes | Correct labels and last target. Recovered from hash-checked CAS after disconnect. Isolated exam and lint passed. |
| 2026-12-22 | WO15b1 | 1 | FAIL | REJECT | confirmed | no | Unused math import (F401). |
| 2026-12-22 | WO15b1 | 2 | PASS | REJECT | withheld | no | Reviewer relied on stale F401 feedback. Resume as WO15b1r for round 3 after disconnect. |
| 2026-12-22 | WO16a1 | 1 | PASS | APPROVE | rejected | no | Only HOLD checked mode permissions. WO16a1g tests denial for all six edges. |
| 2026-12-22 | WO15b1r | 1 | FAIL | REJECT | confirmed | no | Missing Memory import on restart. |
| 2026-12-22 | WO15e | 1 | FAIL | REJECT | confirmed | no | Annotated vehicle values as object, preventing access to nested motor data. |
| 2026-12-22 | WO16a1g | 1 | FAIL | REJECT | confirmed | no | No transition module in the candidate. |
| 2026-12-22 | WO15b1r | 2 | PASS | APPROVE | accepted | yes | Uses updated quaternion and correct gravity sign. Isolated exam, Ruff and strict mypy passed. |
| 2026-12-22 | WO15e | 2 | FAIL | APPROVE | confirmed | no | Unused typing.List (F401) despite reviewer approval. |
| 2026-12-22 | WO16a1g | 2 | PASS | APPROVE | accepted | yes | Common permission check for every mode change. Expanded exam and local lint passed. |
| 2026-12-22 | WO15b2 | 1 | FAIL | REJECT | confirmed | no | Indexed optional GPS, lost east fix and tried to unpack two pairs into eight scalars. |
| 2026-12-22 | WO15e | 3 | PASS | APPROVE | accepted | yes | Full precision normalization via allocate. Both vehicle exams and local lint passed. |
| 2026-12-22 | WO15b2 | 2 | FAIL | REJECT | confirmed | no | Horizontal filter outputs still unused and optional fix typed as a pair. |
| 2026-12-22 | WO16a2 | 1 | FAIL | REJECT | confirmed | no | Edited mission.py instead of creating progress.py. |
| 2026-12-22 | WO15d | 1 | FAIL | REJECT | confirmed | no | Treated Memory as a tuple and shadowed attitude_error. |
| 2026-12-22 | WO15b2 | 3 | FAIL | REJECT | confirmed | no | Fusion assertion and optional fix typing still failed. Split into horizontal GPS update WO15b21 and vertical integration WO15b22. |
| 2026-12-22 | WO16a2 | 2 | FAIL | REJECT | confirmed | no | Unmatched brace, missing returned index and omitted vertical distance. |
| 2026-12-22 | WO15d | 2 | FAIL | REJECT | confirmed | no | Exam and Ruff passed but assigned a tuple to list-valued ri. |
| 2026-12-22 | WO16a2 | 3 | FAIL | REJECT | confirmed | no | Returned mode without waypoint index. Split arrival conditions WO16a21 from progress WO16a22. |
| 2026-12-22 | WO15d | 3 | PASS | APPROVE | accepted | yes | Existing attitude and rate loops wired on all axes, history and list integrals correct. Local exam and lint passed. |
| 2026-12-22 | WO15b21 | 1 | FAIL | REJECT | confirmed | no | Skipped both horizontal predictions entirely when GPS was absent. |
| 2026-12-22 | WO16a21 | 1 | FAIL | REJECT | confirmed | no | Unterminated docstring. |
| 2026-12-22 | WO15b21 | 2 | PASS | REJECT | withheld | no | Reviewer cited previous GPS outage failure although current tests and lint passed. |
| 2026-12-22 | WO16a21 | 2 | FAIL | REJECT | confirmed | no | Used east instead of down to test height. |
| 2026-12-22 | WO15b21 | 3 | FAIL | REJECT | confirmed | no | Again gated prediction on a fix. WO15b21p focuses on the missing prediction in this single function. |
| 2026-12-22 | WO16a21 | 3 | PASS | APPROVE | accepted | yes | Correct down coordinate and full 3D distance, including boundaries. Local exam and lint passed. |
| 2026-12-22 | WO15b21p | 1 | not run | — | no patch | no | Ollama HTTP 500. |
| 2026-12-22 | WO15c1 | 1 | FAIL | REJECT | confirmed | no | Discarded integral and undefined name result after a return. |
| 2026-12-22 | WO15b21p | 2 | FAIL | REJECT | confirmed | no | Reused north GPS pair for both axes. |
| 2026-12-22 | WO15c1 | 2 | FAIL | REJECT | confirmed | no | Did not persist updated integral. |
| 2026-12-22 | WO15c1 | 3 | PASS | APPROVE | rejected | no | Returned zero before initialization instead of regulating to zero speed. WO15c1v adds a moving startup exam. |
| 2026-12-22 | WO15b21p | 3 | PASS | REJECT | withheld | no | Checks passed but reviewer again cited previous feedback. WO15b21x replaces the two-axis exam with one-axis calls and checks axis isolation. |
| 2026-12-22 | WO16a22 | 1 | FAIL | REJECT | confirmed | no | Imported advance_waypoint but never called it. |
| 2026-12-22 | WO15c1v | 1 | FAIL | REJECT | confirmed | no | Unmatched closing brace on velocity call. |
| 2026-12-22 | WO16a22 | 2 | FAIL | REJECT | confirmed | no | Replaced the index with a boolean outside MISSION. |
| 2026-12-22 | WO15c1v | 2 | FAIL | REJECT | confirmed | no | Computed startup acceleration but dropped the integral. |
| 2026-12-22 | WO16a22 | 3 | PASS | APPROVE | rejected | no | Suppressed waypoint advancement for landed=True in MISSION. WO16a22m tests that the flag only affects LAND. |
| 2026-12-22 | WO15c1v | 3 | PASS | APPROVE | accepted | yes | Unconditional velocity feedback and correct integral persistence. Local exam and lint passed. |
| 2026-12-22 | WO15b21x | 1 | PASS | APPROVE | accepted | yes | Correct fix for each axis and predictions during GPS gaps. Local exam and lint passed. |
| 2026-12-22 | WO16a22m | 1 | PASS | APPROVE | accepted | yes | Correct index and checked transitions, including an unrelated landing flag. Isolated exam and lint passed. |
| 2026-12-22 | WO15b22 | 1 | FAIL | REJECT | confirmed | no | Treated function names as submodules. |
| 2026-12-22 | WO15b22 | 2 | FAIL | REJECT | confirmed | no | Added circular packages shadowing the real modules. |
| 2026-12-22 | WO15c2 | 1 | FAIL | REJECT | confirmed | no | Expanded the acceleration tuple into separate hover_force arguments. |
| 2026-12-22 | WO15b22 | 3 | FAIL | REJECT | confirmed | no | Invented *_module imports. Split barometer integration from horizontal and inertial calls. |
| 2026-12-22 | WO15c2 | 2 | FAIL | REJECT | confirmed | no | Passed a variable-length tuple to hover_force. |
| 2026-12-22 | WO15c2 | 3 | FAIL | REJECT | confirmed | no | Annotated a variable-length tuple without fixing its construction. WO15c2t isolates fixed-size tuple construction. |
| 2026-12-22 | WO16c | 1 | FAIL | REJECT | confirmed | no | Invalid tuple indexing and unused type ignores. |
| 2026-12-22 | WO15b221 | 1 | PASS | APPROVE | accepted | yes | Initial altitude sign, missed samples and baro corrections verified. Local exam and lint passed. |
| 2026-12-22 | WO16c | 2 | FAIL | REJECT | confirmed | no | Repeated end events for unchanged labels. |
| 2026-12-22 | WO15c2t | 1 | FAIL | REJECT | confirmed | no | Malformed closing punctuation on final call. |
| 2026-12-22 | WO16c | 3 | FAIL | REJECT | confirmed | no | Target and event exam still failed. Split event edges WO16c1 from executive WO16c2. |
| 2026-12-22 | WO15c2t | 2 | PASS | APPROVE | accepted | yes | Correct axes and single fixed tuple for hover_force. Original exam and local lint passed. |
| 2026-12-22 | WO15b222 | 1 | PASS | APPROVE | accepted | yes | Correct inertial, GPS and baro integration. Original estimator exam and local lint passed. |
| 2026-12-22 | WO16c1 | 1 | PASS | APPROVE | accepted | yes | End before start with no repeated edges. Isolated exam and lint passed. |
| 2026-12-22 | WO15f | 1 | FAIL | REJECT | confirmed | no | Annotated vehicle values and sensors as object. |
| 2026-12-22 | WO16c2 | 1 | FAIL | REJECT | confirmed | no | Copied the exam into flight.py instead of defining Flight. |
| 2026-12-22 | WO15f | 2 | FAIL | REJECT | confirmed | no | Missing Reading import and used gyro instead of inertia. |
| 2026-12-22 | WO16c2 | 2 | FAIL | REJECT | confirmed | no | Imported after executable statements and unpacked a pair into three names. |
| 2026-12-22 | WO15f | 3 | FAIL | REJECT | confirmed | no | Sensor slices not typed as fixed triples. Split sensor decoding WO15f1 from cascade calls WO15f2. |
| 2026-12-22 | WO16c2 | 3 | FAIL | REJECT | confirmed | no | Ruff E402 from test setup ahead of imports. Split state and touchdown WO16c21 from the step WO16c22. |
| 2026-12-22 | WO15f1 | 1 | FAIL | REJECT | confirmed | no | Inferred nested and variable length tuples for gyro and accel. |
| 2026-12-22 | WO16c21 | 1 | PASS | APPROVE | accepted | yes | Checked arming and consecutive low-speed contact estimates. Isolated exam and lint passed. |
| 2026-12-22 | WO15f1 | 2 | FAIL | REJECT | confirmed | no | Variable-length IMU tuples and returned a tuple instead of scalar baro. |
| 2026-12-22 | WO16c22 | 1 | PASS | APPROVE | accepted | yes | Original executive exam including denied arming and landing resets passed. Local lint passed. |
| 2026-12-22 | WO15f1 | 3 | FAIL | REJECT | confirmed | no | Baro fixed but IMU tuples still variable-length. WO15f1t focuses on fixed element selection. |
| 2026-12-22 | WO15f1t | 1 | FAIL | REJECT | confirmed | no | Annotated raw sensor values without extracting the scalar and triples. |
| 2026-12-22 | WO15f1t | 2 | FAIL | REJECT | confirmed | no | Filtered out inertial readings with fix=None and repeated the type errors. |
| 2026-12-22 | WO15f1t | 3 | FAIL | REJECT | confirmed | no | Invalid syntax and hard-coded fallback readings. Split vector extraction WO15f11 from frame handling WO15f12. |
| 2026-12-22 | WO15f11 | 1 | PASS | APPROVE | accepted | yes | Fixed-length sensor tuple extraction. Local exam and lint passed. |
| 2026-12-22 | WO15f12 | 1 | FAIL | REJECT | confirmed | no | Unmatched closing brace. |
| 2026-12-22 | WO15f12 | 2 | FAIL | REJECT | confirmed | no | Made required gyro and accelerometer optional. |
| 2026-12-22 | WO15f12 | 3 | FAIL | REJECT | confirmed | no | Assigned variable-length tuples to fixed optional triples. WO15f12i distinguishes mandatory inputs from optional aids. |
| 2026-12-22 | WO15f12i | 1 | FAIL | REJECT | confirmed | no | Called string endswith on tuple. |
| 2026-12-22 | WO15f12i | 2 | FAIL | REJECT | confirmed | no | Accepted an invalid GPS fix. |
| 2026-12-22 | WO15f12i | 3 | FAIL | REJECT | confirmed | no | Indexed barometer element 2 instead of checking Reading.fix. Split fix filtering WO15f121 from decoding WO15f122. |
| 2026-12-22 | WO15f121 | 1 | PASS | APPROVE | accepted | yes | Correct fix handling. Extra docstrings and redundant list guard have no effect for typed Reading values. Local exam and lint passed. |
| 2026-12-22 | WO15f122 | 1 | PASS | REJECT | withheld | no | Reviewer objected to an unrequested docstring despite passing checks. |
| 2026-12-22 | WO15f122 | 2 | PASS | APPROVE | accepted | yes | Correct fixed IMU vectors, optional GPS and scalar barometer. Original exam and local lint passed. |
| 2026-12-22 | WO15f2 | 1 | FAIL | REJECT | confirmed | no | Used numeric inertia keys and iterated decoded tuple as named sensors. |
| 2026-12-22 | WO15f2 | 2 | FAIL | REJECT | confirmed | no | Extra initialization code accessed nonexistent Reading.name. |
| 2026-12-22 | WO15f2 | 3 | PASS | APPROVE | accepted | yes | Correct inertia mapping and five-stage cascade with controller-local memory. Original exam and local lint passed. |
| 2026-12-22 | S3 exams and K2 harness | — | PASS | — | external | yes | Codex wrote the orders, exams, hover exam adaptation, k2.py, scripts/k2.sh, campaign documentation and tests. AeroForge AI wrote all fc changes. Both hover cases stayed under 0.20 m and 0.13 m/s in the final window. Six harness and smoke tests passed. |
| 2026-12-22 | K2 campaign 01 | 40 cases | PASS | UAV verifier | accepted | yes | Declared in 009be25, flown at f4008b9. Quad 20/20 and hexa 20/20 in sim6. Every verdict in docs/K2_CAMPAIGN_01.json. Full evidence retained on wisdom1. |
| 2026-12-22 | WO17a | 1 | FAIL | REJECT | withheld | no | Unused sys and field. |
| 2026-12-22 | WO17a | 2 | PASS | APPROVE | accepted | yes | Frozen record, default metadata and local checks passed. |
| 2026-12-22 | S4 catalogue | — | — | — | external | yes | Codex examiner specified stable bilingual IDs, severities and integrity entry. No FC implementation. |
| 2026-12-22 | S4 declaration | — | — | — | external | yes | Codex examiner fixed 320 fault cases, 18 pre-arm cases and response tolerances before flight. |
| 2026-12-22 | WO17c | 1 | PASS | APPROVE | accepted | yes | Three imports repointed. Removed trailing whitespace in frame. Local checks pass. |
| 2026-12-22 | S4 verifier and adapter | — | — | — | external | yes | Codex examiner wrote the offline failsafe verifier and adapted sim6 records in the harness and hover exam. |
| 2026-12-22 | WO17b | 1 | FAIL | REJECT | withheld | no | Tuple repetition produced six values. |
| 2026-12-22 | WO17b | 2 | FAIL | REJECT | withheld | no | Incorrect vector rotation. |
| 2026-12-22 | WO17b | 3 | not run | — | withheld | no | Coder timed out. Split cross product from rotation. |
| 2026-12-22 | WO18 | 1 | PASS | APPROVE | withheld | no | Lead rejected missing health defaulting to healthy, including missing charge. Strengthened exam WO18a. |
| 2026-12-22 | WO17b1 | 1 | PASS | APPROVE | accepted | yes | Correct orientation and component order. Local checks passed. |
| 2026-12-22 | WO19 | 1 | FAIL | REJECT | withheld | no | Unmatched closing brace. |
| 2026-12-22 | WO19 | 2 | PASS | APPROVE | accepted | yes | Exhaustive pairwise ordering, unknown input rejection and local checks pass. |
| 2026-12-22 | WO20a | 1 | PASS | APPROVE | accepted | yes | Sensor predicates at and around thresholds pass. No simulator access. |
| 2026-12-22 | WO17b2 | 1 | PASS | APPROVE | accepted | yes | Both cross products correct. 300 random rotations and both linters passed. |
| 2026-12-22 | WO18a | 1 | FAIL | REJECT | withheld | no | Two unused mypy ignores. |
| 2026-12-22 | WO18a | 2 | PASS | APPROVE | accepted | yes | All eight checks, disable switches, missing inputs and boundaries pass. |
| 2026-12-22 | WO17d | 1 | PASS | APPROVE | accepted | yes | Single import change. FC fully detached from simulator. |
| 2026-12-22 | S4 decoupling regression | 54 tests | PASS | — | external | yes | FC and K2 smoke green at 8c29b28. Codex added CI import rules isolating FC from sim6 and the verifier from core. |
| 2026-12-22 | WO20b | 1 | FAIL | REJECT | withheld | no | Malformed triple quotes inside docstring. |
| 2026-12-22 | WO20b | 2 | FAIL | REJECT | withheld | no | Did not emit immediate NAV edge correctly. |
| 2026-12-22 | WO20b | 3 | FAIL | REJECT | withheld | no | Extra untyped test code failed strict mypy. Split timing from iteration. |
| 2026-12-22 | WO21b | 1 | PASS | APPROVE | accepted | yes | All six airborne phases covered. No ground override. Local checks passed. |
| 2026-12-22 | S4 K3 fault rig | — | pending | — | external | yes | Codex wrote the sim6 harness, recorder, pinned launcher and matrix accounting. Requires the WO23 pilot before use. |
| 2026-12-22 | WO21a | 1 | FAIL | REJECT | withheld | no | Unused default_params import. |
| 2026-12-22 | WO21a | 2 | PASS | REJECT | withheld | no | Reviewer cited earlier unused import despite passing checks. |
| 2026-12-22 | WO21a | 3 | PASS | APPROVE | accepted | yes | Denials leave flight disarmed, independent state and local checks pass. |
| 2026-12-22 | K2 regression | 40 cases | PASS | UAV verifier | accepted | yes | a2b08f2, 20/20 per vehicle. Archive hash verified on wisdom1. |
| 2026-12-22 | WO20b1 | 1 | FAIL | REJECT | withheld | no | Repeated trigger on second bad sample. |
| 2026-12-22 | WO20b1 | 2 | FAIL | REJECT | withheld | no | Invalid deletion of a function call. |
| 2026-12-22 | WO20b1 | 3 | PASS | APPROVE | accepted | yes | Correct one-shot trigger, interruption reset and clear. Local checks pass. |
| 2026-12-22 | WO22b | 1 | FAIL | REJECT | withheld | no | RTL target or mode wrong away from home. |
| 2026-12-22 | WO22b | 2 | PASS | APPROVE | accepted | yes | Six-second hold, local descent, touchdown and normal RTL verified. |
| 2026-12-22 | WO20b2 | 1 | FAIL | REJECT | withheld | no | Unused sys import. |
| 2026-12-22 | WO20b2 | 2 | FAIL | REJECT | withheld | no | Missing Any import. |
| 2026-12-22 | WO20b2 | 3 | FAIL | REJECT | withheld | no | Wrong timer set after recovery. Split delay lookup from direct iteration. |
| 2026-12-22 | WO20b21 | 1 | PASS | APPROVE | accepted | yes | Correct AFP lookup with immediate fallback. Local checks pass. |
| 2026-12-22 | WO20b22 | 1 | PASS | APPROVE | accepted | yes | Original multi-fault exam and local checks pass, including simultaneous edges and interrupted delays. |
| 2026-12-22 | WO22a | 1 | FAIL | REJECT | withheld | no | Missing indented block. |
| 2026-12-22 | WO22a | 2 | FAIL | REJECT | withheld | no | Wrong module paths, omitted fc. |
| 2026-12-22 | WO22a | 3 | FAIL | REJECT | withheld | no | Failed first GPS activation message assertion. Split escalation from edge handling. |
| 2026-12-22 | WO22a1 | 1 | FAIL | REJECT | withheld | no | Undefined p in comprehension. |
| 2026-12-22 | WO22a1 | 2 | PASS | REJECT | withheld | no | Checks passed, reviewer still cited undefined p. |
| 2026-12-22 | WO22a1 | 3 | PASS | APPROVE | accepted | yes | Highest configured action captured only on escalation. Local exam and lint pass. |
| 2026-12-22 | WO22a2 | 1 | FAIL | REJECT | withheld | no | Dropped clear outside MISSION. |
| 2026-12-22 | WO22a2 | 2 | FAIL | REJECT | withheld | no | Broke loop after one fault, dropped second trigger. |
| 2026-12-22 | WO22a2 | 3 | FAIL | REJECT | withheld | no | Simultaneous trigger exam still failed. Split batch predicate. |
| 2026-12-22 | WO22a21 | 1 | PASS | APPROVE | accepted | yes | Prefix detection correct for mixed batches. Local checks pass. |
| 2026-12-22 | WO22a22 | 1 | FAIL | REJECT | withheld | no | No importable respond function. |
| 2026-12-22 | WO22a22 | 2 | PASS | APPROVE | accepted | yes | Batch preserved, one strongest action, no downgrade on clear. Original exam and lint pass. |
| 2026-12-22 | WO23 | 1 | FAIL | REJECT | withheld | no | Incomplete if statement. |
| 2026-12-22 | WO23 | 2 | FAIL | REJECT | withheld | no | Nonexistent is_disarmed and incompatible types. |
| 2026-12-22 | WO23 | 3 | FAIL | REJECT | withheld | no | Nonexistent Flight.disarmed and unpacked triple into two. Split monitor from orchestration. |
| 2026-12-22 | WO23a | 1 | FAIL | REJECT | withheld | no | Malformed trailing punctuation. |
| 2026-12-22 | WO23a | 2 | PASS | REJECT | withheld | no | Reviewer cited earlier syntax error despite passing checks. |
| 2026-12-22 | WO23a | 3 | PASS | REJECT | withheld | no | Reviewer again cited stale syntax finding. Delegate eligibility to existing table in WO23a1. |
| 2026-12-22 | WO23a1 | 1 | PASS | APPROVE | accepted | yes | Table eligibility, low battery, clear and immediate innovation checks pass. |
| 2026-12-22 | WO23b | 1 | FAIL | REJECT | withheld | no | Missing Pilot class. |
| 2026-12-22 | WO23b | 2 | FAIL | REJECT | withheld | no | Unrequested constructor broke arming. Extra nesting in output. |
| 2026-12-22 | WO23b | 3 | FAIL | REJECT | withheld | no | Constructor and target nesting still wrong. Use Gate directly and examine a free function. |
| 2026-12-22 | WO23b1 | 1 | PASS | APPROVE | accepted | yes | Correct arming guard, monitor, guidance and catalogue edges. Extra explanatory comments and docstring harmless. Local checks pass. |
| 2026-12-22 | S4 exams and properties | 10,000 × 24 | PASS | — | external | yes | Codex wrote the work orders, private-reference-checked exams, random pilot and arbitration properties, all-phase checks and smoke tests. |
| 2026-12-22 | S4 preflight verifier | 2 false alarms | corrected | — | external | yes | CI smoke rejected ordinary waypoint progress during confirmation. Codex fixed the examiner before campaign 01, retaining the radius and all deadlines. Original files replayed PASS. |
| 2026-12-22 | S4 campaign 01 | 338 cases | PASS | failsafe verifier | accepted | yes | Declared c3059ea, flown 464eb6b. All four faults 80/80 each, 16 denials and two healthy controls. All evidence hashes and offline replays verified. |
| 2026-12-22 | S4 audit | 55 rounds | PASS | — | external | yes | 28 orders, 19 AI merges, eight failed orders split and one lead rejection re-examined. All round records matched wisdom1. CI 787 passed, 9 skipped, 8 import contracts kept. |

## K4 · 2026-12-28

Codex (external examiner) wrote the campaign design, contract, release tool, catalogue additions, admission, independent verifier, tamper tests and WO24a–d and WO25 exams. No vehicle implementation in those commits. The existing ground canonical encoder, K3 Gate, mode table, health denials and numeric PID relations supply the independent exam expectations.

Codex (external) implemented the ground transport, sim6 recorder, network-disabled runner, worker integration, dashboard text, archive comparison and operator tests. Historical T1 replay explicitly retains v1 admission. Vehicle decoding, gating, acknowledgments and cruise implementation remain reserved for the AI orders.

Amendment 1 (external, Codex). Before the first order, replaced the unused per-axis WO25 with WO25a–d. All eight standalone exams WO24a–d and WO25a–d passed with private in-memory references outside the checkout. Codex implemented the research admission binding, arming observations, outbound bridge and 400 Hz truth examination.

| Date | Order | Round | Exam | Reviewer | Decision | Merged | Notes |
|---|---|---:|---|---|---|---|---|
| 2026-12-28 | WO24a | 1 | FAIL | REJECT | withheld | no | Non-object JSON crash, typing and lint errors. |
| 2026-12-28 | WO24a | 2 | FAIL | REJECT | withheld | no | Unsupported loads keyword, invalid comparisons and lint. |
| 2026-12-28 | WO24a | 3 | FAIL | REJECT | withheld | no | CRC mismatch despite clean lint. Split canonical wire/CRC from field validation, retaining original exam. |
| 2026-12-28 | WO24a1 | 1 | PASS | APPROVE | withheld | no | Operator caught scalar-only return type excluding body objects and an extraneous print demo. Re-examine exact signature and no print in WO24a11. New precise model profiles from 22b8e2a onward. |
| 2026-12-28 | WO24a11 | 1 | FAIL | REJECT | withheld | no | Accepted a malformed frame. |
| 2026-12-28 | WO24a11 | 2 | PASS | APPROVE | accepted | yes | Canonical bytes, nested payload and exact CRC verified. Local exam and lint passed. |
| 2026-12-28 | WO24a2 | 1 | FAIL | REJECT | withheld | no | Boolean version accepted, unused import. |
| 2026-12-28 | WO24a2 | 2 | FAIL | REJECT | withheld | no | Lint passed, true still accepted as 1. |
| 2026-12-28 | WO24a2 | 3 | FAIL | REJECT | withheld | no | Same boolean defect. Separate numeric predicate and original decoder exam. |
| 2026-12-28 | WO24a21 | 1 | PASS | APPROVE | accepted | yes | Exact numeric types and finite time checked. Local exam and lint passed. |
| 2026-12-28 | WO24a22 | 1 | FAIL | REJECT | withheld | no | Set membership crashed on list-valued type. |
| 2026-12-28 | WO24a22 | 2 | PASS | APPROVE | withheld | no | Operator found singleton arrays accepted as message types. Add singleton, nested list and dict cases. |
| 2026-12-28 | WO24a23 | 1 | PASS | APPROVE | accepted | yes | Original decoder exam and additional type probes passed, local lint clean. |
| 2026-12-28 | WO24b | 1 | FAIL | REJECT | withheld | no | Invalid syntax. |
| 2026-12-28 | WO24b | 2 | FAIL | REJECT | withheld | no | Looked for transitions on str. |
| 2026-12-28 | WO24b | 3 | FAIL | REJECT | withheld | no | Nonexistent Mode and transitions. Split permission from mutation. |
| 2026-12-28 | WO24b1 | 1 | PASS | APPROVE | accepted | yes | Full mode and protection matrix passed without state changes. |
| 2026-12-28 | WO24b2 | 1 | PASS | APPROVE | accepted | yes | Allowed actions latch the anchor and mode. Original exam and local lint passed. |
| 2026-12-28 | WO24c | 1 | FAIL | REJECT | withheld | no | Missing Any import. |
| 2026-12-28 | WO24c | 2 | FAIL | REJECT | withheld | no | Invalid Flight.denial and mission equality. |
| 2026-12-28 | WO24c | 3 | FAIL | REJECT | withheld | no | Indexed arm result as a dictionary. Split upload, arming and command dispatch. |
| 2026-12-28 | WO24c1 | 1 | PASS | APPROVE | accepted | yes | Exact payload and mode checks passed, including nested key order and bool vs int. |
| 2026-12-28 | WO24c2 | 1 | FAIL | REJECT | withheld | no | Denied even a valid ARM attempt before health checks. |
| 2026-12-28 | WO24c2 | 2 | FAIL | REJECT | withheld | no | Inverted permission. |
| 2026-12-28 | WO24c2 | 3 | FAIL | REJECT | withheld | no | Still inverted. Split readiness truth table and gate call. |
| 2026-12-28 | WO24c21 | 1 | PASS | APPROVE | accepted | yes | Only loaded, unstarted and DISARMED qualifies across all mode combinations. |
| 2026-12-28 | WO24c22 | 1 | PASS | APPROVE | accepted | yes | Readiness and K3 denial propagation pass the original arming exam. |
| 2026-12-28 | WO24c3 | 1 | FAIL | REJECT | withheld | no | ARM accepted extra fields. |
| 2026-12-28 | WO24c3 | 2 | PASS | APPROVE | withheld | no | Operator found special case for empty params and premature action delegation. Examine arbitrary extra keys and explicit START guard. |
| 2026-12-28 | WO24c4 | 1 | PASS | APPROVE | withheld | no | Operator found unknown commands after LAND got LINK_PROTECTED instead of LINK_MODE. Examine both refusal IDs while latched. |
| 2026-12-28 | WO24c5 | 1 | FAIL | REJECT | withheld | no | Missing argument to upload. |
| 2026-12-28 | WO24c5 | 2 | FAIL | REJECT | withheld | no | START accepted extra field. |
| 2026-12-28 | WO24c5 | 3 | FAIL | REJECT | withheld | no | Extra field on protective action accepted. Split command shape from routing. |
| 2026-12-28 | WO24c51 | 1 | PASS | APPROVE | accepted | yes | Only authorized names and shapes reach dispatch. All malformed cases rejected. |
| 2026-12-28 | WO24c52 | 1 | PASS | APPROVE | accepted | yes | Original and expanded command exams pass with uniform validation. |
| 2026-12-28 | WO24d | 1 | FAIL | REJECT | withheld | no | src/aeroforge/core/fc/link.py:48: error: Name "consume_sequence" already defined on line 41  [no-redef] |
| 2026-12-28 | WO24d | 2 | FAIL | REJECT | withheld | no | AssertionError |
| 2026-12-28 | WO24d | 3 | FAIL | REJECT | withheld | no | AssertionError |
| 2026-12-28 | WO25a | 1 | FAIL | REJECT | withheld | no | src/aeroforge/core/fc/memory.py:39: error: unmatched '}'  [syntax] |
| 2026-12-28 | WO25a | 2 | FAIL | REJECT | withheld | no | src/aeroforge/core/fc/memory.py:39: error: unmatched '}'  [syntax] |
| 2026-12-28 | WO25a | 3 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO25b | 1 | FAIL | REJECT | withheld | no | E   AssertionError: assert (2.0 < 1e-10) |
| 2026-12-28 | WO25b | 2 | FAIL | REJECT | withheld | no | E   AssertionError: assert (2.0 < 1e-10) |
| 2026-12-28 | WO25b | 3 | FAIL | REJECT | withheld | no | E   AssertionError: assert (2.0 < 1e-10) |
| 2026-12-28 | WO24d1 | 1 | FAIL | REJECT | withheld | no | reviewer only |
| 2026-12-28 | WO24d1 | 2 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO26a | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO26b | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO26c | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO26d | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO25b1 | 1 | FAIL | REJECT | withheld | no | E   AssertionError: assert (2.0 < 1e-10) |
| 2026-12-28 | WO25b1 | 2 | FAIL | REJECT | withheld | no | E   AssertionError: assert (0.8253044106243391 < 1e-10) |
| 2026-12-28 | WO25b1 | 3 | FAIL | REJECT | withheld | no | E   AssertionError: assert (2.0 < 1e-10) |
| 2026-12-28 | WO25b11 | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO25b12 | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO25b13 | 1 | FAIL | REJECT | withheld | no | src/aeroforge/core/fc/track.py:15: error: Argument 1 to "shorten" has incompatible type "float"; expected "tuple[fl |
| 2026-12-28 | WO25b13 | 2 | FAIL | REJECT | withheld | no | src/aeroforge/core/fc/track.py:15: error: Unsupported operand types for * ("float" and "tuple[float, float]")  [operator] |
| 2026-12-28 | WO25b13 | 3 | FAIL | REJECT | withheld | no | src/aeroforge/core/fc/track.py:9: error: Unsupported operand types for * ("float" and "tuple[float, float]")  [operator] |
| 2026-12-28 | WO25c1 | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO25b14 | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO25e | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO25f | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO25g | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO25c3 | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO25d | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO27a | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO27b | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO27c | 1 | FAIL | REJECT | withheld | no | src/aeroforge/core/fc/way_home.py:49: error: Call to untyped function "path_length" in typed context  [no-untyped-call] |
| 2026-12-28 | WO27c | 2 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO27d | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO27e | 1 | FAIL | REJECT | withheld | no | reviewer only |
| 2026-12-28 | WO27e | 2 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO27f | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO27g | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO27h | 1 | FAIL | REJECT | withheld | no | reviewer only |
| 2026-12-28 | WO27h | 2 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO27i | 1 | FAIL | REJECT | withheld | no | E   AssertionError: assert ('RTL', 'NONE..., 60.0, -9.0)) == ('LAND', 'LAN..., 60.0, -9.0)) |
| 2026-12-28 | WO27i | 2 | FAIL | REJECT | withheld | no | E   AssertionError: assert ('RTL', 'NONE..., 60.0, -9.0)) == ('LAND', 'LAN..., 60.0, -9.0)) |
| 2026-12-28 | WO27i | 3 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO27j | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO27k | 1 | FAIL | REJECT | withheld | no | src/aeroforge/core/fc/link_route.py:2: error: Module "typing" has no attribute "tuple"; maybe "Tuple"?  [attr-defined] |
| 2026-12-28 | WO27k | 2 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO27l | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO27m | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO27n | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO27o | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO27p | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO27q | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO28a | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO28b | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO28c | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO28d | 1 | FAIL | REJECT | withheld | no | E   UnboundLocalError: cannot access local variable 'along_gain' where it is not associated with a value |
| 2026-12-28 | WO28d | 2 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO28e | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO28f | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO28g | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO28h | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO28i | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO28j | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO28k | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO28l | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO28m | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO28n | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO28o | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO28p | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO28q | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO28r | 1 | FAIL | REJECT | withheld | no | src/aeroforge/core/fc/fence.py:17: error: Returning Any from function declared to return "bool"  [no-any-return] |
| 2026-12-28 | WO28r | 2 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO28s | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO28t | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO29a | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO29b | 1 | FAIL | REJECT | withheld | no | src/aeroforge/core/fc/level.py:3: error: Cannot find implementation or library stub for module named "aeroforge.core.fc.quaternion"  [import |
| 2026-12-28 | WO29b | 2 | FAIL | REJECT | withheld | no | src/aeroforge/core/fc/level.py:22: error: Incompatible return value type (got "tuple[float, ...]", expected "tuple[float, float, float, floa |
| 2026-12-28 | WO29b | 3 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO29c | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO29d | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO29e | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO29f | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO29g | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO29h | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO29i | 1 | FAIL | REJECT | withheld | no | E   TypeError: 'bool' object is not subscriptable |
| 2026-12-28 | WO29i | 2 | PASS | APPROVE | withheld | no | Also edited monitor.py and removed a default there. Refused by the merge guard, order made clearer. |
| 2026-12-28 | WO29i | 1 | FAIL | REJECT | withheld | no | E   TypeError: 'bool' object is not subscriptable |
| 2026-12-28 | WO29i | 2 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO29j | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO29k | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO29l | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
| 2026-12-28 | WO29m | 1 | PASS | APPROVE | accepted | yes | Prepared order, merged by the feeding script after its exam, Ruff and mypy. |
