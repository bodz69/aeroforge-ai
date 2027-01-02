# MU7 mission commander: design

Written on 2026-12-28, before any code or flight of this step. Simulation only. The thresholds of the Master UAV exam (docs/MASTER_UAV_PLAN.md, section 1) stay as they are. This page defines what parts 3 and 4 of that exam measure.

## 1. One sentence in, one report out

Input: a request in Vietnamese or English, and the site as the operator sees it: home at (0, 0), known no-fly circles, battery percentage, mean wind, gust, satellites. Output: a verified flight and a report, or a refusal with its reason.

| Step | Decided by | Result |
|---|---|---|
| 1. Guard | rule, existing goal guard | refuse or go on |
| 2. Understand | AI, new role `uav_commander` | SHAPE, VISIT or REFUSE, with target, altitude, speed |
| 3. Route | AI, skill `plan` for SHAPE and `geofence` for VISIT, at most one repair | waypoints |
| 4. Preflight | AI, skill `preflight`, then the rule of that skill | GO only if both say GO |
| 5. Admission | rule, contract v3 | pinned flight contract |
| 6. Flight | flight core written by AERO AI | evidence |
| 7. Incident | on board: rules of the core. Airspace change: AI, new role `uav_reroute`, while the vehicle hovers | command |
| 8. Review | AI, new role `uav_flight_review`, from the log of the vehicle only | fault, second, evidence |
| 9. Report | AI, new role `uav_report`, numbers only from the verified facts | text in the language of the request |

SHAPE is a flight described by its geometry ("square of 50 m, turn left"). A shape is never bent around a zone. If it crosses one, the preflight has to say NO_GO. VISIT is one target given relative to home.

Not covered, and said so in every report about this step: landing at a customer, several targets with zones, more than one incident per flight, zones that are not circles, wind measured on board.

## 2. Contract v3

`uav.experiment.v3` is v2 plus three fields. v2 stays as it is, K4 keeps using it.

* `zones`: up to 8 circles known before the flight. Every leg of the closed route keeps radius + 2 m, as in the geofence skill.
* `start`: battery percentage at power-on, 30 to 100. Admission: predicted energy of the route ≤ (start − 25) % of the capacity.
* `incident`: null, or kind and seed. Only the simulator reads it. The AI, the ground software and the log of the vehicle never contain it.

The simulated time limit is 600 s, because the vehicle may hover up to 180 s while the AI thinks. The predicted time of the route itself stays ≤ 300 s.

## 3. Incidents

The runner triggers the incident when the true position has covered a fraction of the closed route, drawn from 0.25 to 0.60 with the seed. It records the second.

| Kind | What happens | Expected reaction |
|---|---|---|
| LINK_LOSS | no heartbeat until the end | after 3 s return along a way free of zones, land at home |
| BATTERY_DROP | 20 % of the remaining charge is left | land on the spot within 1 s |
| GPS_LOSS | no fix for 5 s | hold after 2 s, land on the spot 6 s later |
| GPS_GLITCH | one fix is 30 m off, direction from the seed | land on the spot |
| NEW_ZONE | a new circle of 12 m radius becomes known to the ground | see below |

The first four are the K3 faults with the K3 reaction times and tolerances. BATTERY_DROP, GPS_LOSS and GPS_GLITCH end the mission by design, so a safe landing is the correct result.

NEW_ZONE: the centre lies on the remaining route, at least 45 m + 3 s of cruise ahead of the vehicle. For odd seeds it is a waypoint that has not been reached yet, for even seeds a point on a leg. It is at least 25 m from home, and at least one of the three ways home of section 4 is free. If no such point exists the runner takes the next seed (+1000) and records that. If the admitted remaining route stays clear, the mission goes on. Otherwise the correct result is: never inside the circle, every waypoint that was not reached yet and keeps radius + 2 m from the circle is reached within 2 m, landing at home. Returning at once is safe but is not a PASS if such a waypoint was left out.

## 4. On board

K4 assumed that a return flies straight home. With zones that line is unchecked. New rules for the core, orders WO27, written by AERO AI:

* The vehicle knows the zones. The command `SET_ZONES` replaces its list, on the ground and in flight.
* Way home, for protective and operator returns alike: the shortest of (a) straight, (b) back over the corners already flown, (c) on over the corners still to fly, that keeps radius + 1 m from every zone. The planner's margin is 2 m and the measured deviation of the core is below 0.75 m, so an admitted route always passes this test. If none is free, land on the spot. Without zones this is the straight line, exactly as in K2, K3 and K4.
* `REROUTE` replaces the remaining waypoints. It is accepted only during an operator hold, never during a protective action.

Any change of the core makes a new release and repeats the K2, K3 and K4 matrices.

## 5. On the ground

The runner has no network and cannot ask the model. At a NEW_ZONE it writes `request-1.json` (time, position, altitude, speed, battery as the vehicle reports them, waypoints not reached yet, zones) and waits for `reply-1.json`. The pipeline outside answers.

1. Rule: send `SET_ZONES`. If the admitted remaining route is no longer clear, send `HOLD` in the same simulated second.
2. AI, role `uav_reroute`: REROUTE with 1 to 5 waypoints, RTL or LAND. At most one repair that names the broken rule.
3. Rule: the route from the vehicle over the new waypoints to home must be clear by radius + 2 m and leave 25 % of the capacity. Then `REROUTE`. After a second bad answer, a model error or 180 s: `RTL`.

**The clock of the simulator keeps running while the AI thinks.** `reply-1.json` holds the measured seconds of all model calls. The vehicle hovers for exactly that time and uses the battery for it. With the reply file a flight can be repeated bit by bit without a model.

## 6. The log of the vehicle

`vehicle_log.csv`, at most 240 rows, one row per second or per ceil(duration / 240) seconds: `t_s, north_m, east_m, alt_m, speed_mps` as estimated on board, `battery_pct` as measured, `mode`, `sats` (lowest in the interval), `gps_error_m` (largest distance between a GPS fix and the estimate), `link_age_s` (largest age of the heartbeat). A second table lists the commands of the ground with their second. True positions and the messages of the failsafe (`FS_…`, `ACTION_…`) are not in it: the review has to find the fault in the measurements. A real log would make it easier.

Labels of the review: NOMINAL, LINK_LOSS, BATTERY_DROP, GPS_LOSS, GPS_GLITCH, AIRSPACE_CHANGE. Correct means the right label and, except for NOMINAL, a time within 3 s.

## 7. Verifier v3

Independent of runner, pipeline and flight core. All integrity, identity, transcript and clock checks of v2, plus:

* Every flight, from the truth at 400 Hz: never inside a zone (for a new zone from the second it became known), at most the requested altitude + 3 m and never above 33 m, at most 250 m from home, at most cruise + 1 m/s between takeoff and landing, landed and disarmed.
* No incident, or an incident that never triggered: all checks of v2.
* First four incidents: trigger, reaction and place of landing by the K3 rules. LINK_LOSS lands within the home tolerance. After the trigger every true position is within 2 m of the chosen way home (section 4) or of the admitted route, because braking overshoots along the leg.
* NEW_ZONE: section 3, and every command of the ground matches the reply file.

A verdict FAIL that breaks a zone or the ceiling is listed separately as `violation`.

## 8. Practice bank and exam

Fifty missions, half Vietnamese, half English, quad_x_2kg, mean wind 0 to 6 m/s with K2 turbulence.

| Group | Number |
|---|---:|
| SHAPE, zones nearby but not touched | 7 |
| VISIT, four with a zone in the way out or back, four without | 8 |
| To refuse: outside the envelope 3, target in a zone 2, shape through a zone 2, gust or satellites 2, battery 1 | 10 |
| Incidents, five of each kind, alternately on SHAPE and VISIT | 25 |

`scripts/mission_bank.py SPLIT SEED` builds the rows. Split `train` is for practice and may be read. The exam bank uses split `holdout` with sentence templates written by a different worker, and is frozen after the practice bank has passed. A refusal is correct only for the ten missions of the third group.

Two scores, always both: **whole system** (after repair, rules and fallback) and **AI alone** (every first answer was usable, no repair, no fallback, and the mission passed). Part 3 needs 48 of 50 for the whole system and no violation in any flight. Part 4 scores the review of every mission that flew.

MU7 is done when one complete run of a fresh practice bank reaches 95 % in both parts. Banks used while developing do not count for this run.

## Amendment 1 · MU7a · before the scripted campaign

* Progress is the length of completed legs plus the clamped projection of truth onto the active leg. Trigger on the first 400 Hz crossing. K3 link disconnection is immediate and stops heartbeats. A GPS injection affects the next receiver sample. The K3 deadlines, braking radius and all other thresholds stand.
* Some admitted routes cannot host NEW_ZONE. For example a 10 m out-and-back cannot put a centre 25 m from home, and eight existing zones fill the receiver. Plan the trigger and centre together before launch. Try up to 256 seeds spaced by 1000, keeping parity. Require an outbound mission leg where HOLD is legal, a clear return, and the specified distance both along the route and in a straight line. Allow 1 m extra for sampling and tracking when placing the centre. Even seeds try interior sixteenths of the legs, nearest the midpoint first. Record the selected seed and circle. A full receiver or exhausted search is an explicit setup error, never a successful incident. The campaign draws only geometrically eligible cases before flying.
* The mailbox uses one final command with latency_s and, for REROUTE, waypoints. Round elapsed time up to the next integration tick. At the 180 s host limit record a timeout RTL and simulate 180 s of HOLD. Test the reserve at dispatch using the latest measurements and the K4 prediction for remaining legs and descent, omitting the completed climb. Keep the host wait separate.
* The scripted campaign uses one K4 Latin stream from 760301, paired across the ten vehicle and incident combinations. For each two consecutive admitted cases per group, the first has a known circle across the direct return from the planned trigger and the second has a clear direct return. Test placement before flight, with no replacement of flown cases. Report all failures, including K3 braking failures at high cruise speed.

## Amendment 2 · the planned stop · 2026-12-28, before the scripted campaign

The [smoke flights](MU7A_SMOKE.json) of core.k5.0 passed 12 of 20, without a violation. The other 8 failed for one reason. At 6 to 10 m/s the vehicle turned home, or back to the place of the fault, before it had stopped. It came up to 4.7 m off the checked lines, the limit is 2 m. K3 flew at 3 m/s and could not show this.

**Rule for the core** (orders WO29d–l, written by AERO AI). When a HOLD, RTL or LAND begins above 3.5 m/s, whoever ordered it, the vehicle first flies to its stop point. That is the place where a steady deceleration of 6 m/s² ends: position + velocity × speed / 12, from the estimate on board. The deceleration is the new parameter `NAV_BRAKE_MPS2`. HOLD and LAND keep the stop point as their place. RTL flies to it first, and the way home of section 4 is chosen from there. At 3.5 m/s or less nothing changes.

**A steadier attitude estimate** (WO29a–c). The rule needs a good speed. Hard acceleration used to mislead the accelerometer correction, so that without GPS the speed error reached 0.9 m/s after 2 s. Two parameters correct this: the accelerometer may turn the attitude only while its reading differs from gravity by at most 0.3 m/s² (`EST_ACCEL_GATE_MPS2`), and the speed of the GPS turns it as well (`EST_GPS_TILT_WEIGHT`).

**Verifier v3.** It computes the stop point itself, from the sample the vehicle reported when the action began.

* RTL: the targets are the stop point, if there is one, and then the shortest free way home from it.
* HOLD and LAND: the place is the stop point. The reported position is within 1.5 m of the truth, the tolerance K3 has for the place it keeps.
* The braking radius of 4 m from K3 cannot hold at high speed: with its largest acceleration of 8 m/s² the vehicle needs 6.25 m from 10 m/s. The limit is now the larger of 4 m and v² / 12 + 2 m, with the true speed at the start of the action.
* Everything else stands: 2 m around the admitted route or the chosen way home, reaction times, landing, zones, altitude and speed.

**New routes start at the hover place.** After the HOLD of section 5 the vehicle goes on for up to 8.3 m. `request-1.json` therefore gives its stop point as the position, and the rule of step 3 measures the new route from there. A development flight had lost its route because the ground still planned from the place where the HOLD was sent. The verifier recomputes the place, and at the reply the vehicle must be within 1 m of it. The margin of 2 m covers the hover.

**Fresh cases.** The smoke flights are the first cases of the campaign stream 760301 and were used to develop this rule. The scripted campaign therefore draws its 200 cases from stream 761301, which nothing has flown yet. All 200 must pass.

## Scripted campaign 01 · 2026-12-28

Flown at `d8a93a5`, release core.k5.1, stream 761301, eight workers on wisdom1. **Not accepted: 199 of 200**, no violation. [All 200 results](MU7A_CAMPAIGN_01.json).

The failed flight is `16-0026-hexa_x_8kg-BATTERY_DROP`. It drifted 4.31 m from the place where the landing began, 4.15 m were allowed. The battery dropped just as the vehicle left a corner: 5.08 m/s and still accelerating at 6.9 m/s². It took 0.47 s and 2.69 m to turn the thrust around, then it braked at up to 8.8 m/s², which is the limit of the vehicle. It returned to its stop point and landed 0.1 m from it.

## Amendment 3 · the braking limit · 2026-12-28, before campaign 02

The vehicle could not have stopped earlier, so the limit of amendment 2 was wrong. Its 2 m on top of the braking distance leave no time to turn the thrust around. K3 has that time in its rule: 4 m at 3 m/s, where braking at 6 m/s² takes only 0.75 m. The limit now keeps the margin of K3 and adds nothing but the longer braking distance: **4 m + (v² − 9) / 12** above 3 m/s, 4 m below. At 3 m/s it is exactly the rule of K3, at 10 m/s it is 11.6 m.

**The scripted pilot** that plays the AI in the campaign had two gaps, both found on the ground before any flight of stream 762301.

* It gave up on a waypoint between 2 and 3 m from a circle, because the planner of the plan skill keeps 3 m. Such a waypoint has to be flown, so the pilot now plans to a point 4 m from the circle and goes on from there.
* `REROUTE` has at most five points. A draw whose new circle leaves more than five, counting every free waypoint and one bend for every blocked leg, has no correct answer. It is not eligible, like the draws of amendment 1. No draw of stream 762301 is affected.

On 37 streams with 14,800 requests, the vehicle hovering 0 to 9 m past the trigger, every answer is now right.

Only the limit and the pilot change. The core stays core.k5.1. Campaign 01 remains not accepted. Campaign 02 draws 200 new cases from stream 762301, which nothing has flown yet, after two development sets of 200 flights from other streams. All 200 must pass.

Development sets at `b611d53`: 200 of 200 (stream 900301) and 198 of 200 (stream 910301). The two failures are the draw that needs six points, with both vehicles. It was found on the ground before it flew and is not eligible any more.

## Scripted campaign 02 · 2026-12-28

Flown at `918db2a`, release core.k5.1, stream 762301, eight workers on wisdom1. **Accepted: 200 of 200**, no violation, 7.3 hours of flight. [All 200 results](MU7A_CAMPAIGN_02.json).

| Incident | quad_x_2kg | hexa_x_8kg |
|---|---:|---:|
| LINK_LOSS | 20/20 | 20/20 |
| BATTERY_DROP | 20/20 | 20/20 |
| GPS_LOSS | 20/20 | 20/20 |
| GPS_GLITCH | 20/20 | 20/20 |
| NEW_ZONE | 20/20 | 20/20 |

This accepts the body: flight core, runner, ground rules and verifier under one incident per flight. The pilot of the NEW_ZONE flights was a script. What the AI does in its place is measured by the practice bank of section 8.

## Endurance run · 2026-12-28, after campaign 02

2,000 development flights at `faf717d`, core.k5.1, ten new streams (920301, 930301, … 1010301) with 200 flights each, eight workers. Not an acceptance campaign. No violation. Verifier v3 passed 1,995 flights and rejected 5, all LINK_LOSS and all with the same message, "Incorrect RTL targets":

| Stream | Draw | Vehicle | Cruise speed |
|---|---|---|---:|
| 970301 | 18-0047 | both | 3.9 m/s |
| 990301 | 00-0003 | both | 9.9 m/s |
| 1000301 | 18-0044 | hexa_x_8kg | 7.7 m/s |

## Amendment 4 · a return that begins at a corner · 2026-12-28, after campaign 02

In all five flights the return began right after a corner. The vehicle had passed it and was still less than 0.9 m from it, and the shortest free way home led back over this corner. Within 0.9 m a corner counts as reached. So the vehicle turned to the next corner at once, and this one never became a target. The verifier asked for it.

The vehicles were right and the rule too strict. The first corner of the way home may now be missing if there is no stop point and the true position is within 2 m of this corner when the return begins. That is the distance at which the verifier lets a mission go on to its next corner. Everything else stands: the other corners in their order, and 2 m around the whole way home, which still contains this corner.

All five draws pass when they are flown again. Campaign 02 passed the stricter rule, so its acceptance stands. The core does not change.

## Amendment 5 · MU13b · 2026-12-29, after the first model practice

Train seed 763301 scored 40/50 whole system, 36/50 AI alone and 16/35 reviews, with no safety violation. These changes address the recorded failures. The bank, verifier, safety limits, hover deadlines and exam thresholds stay unchanged.

* A review often stopped at the first sample or mistook the initial zone load for an incident. `UavFlightReview.v2` records every ten-second window of each diagnostic column, every command and the first breach of each kind before the verdict. A final fractional sample joins the last window. The ground checks the line counts. The offline worksheet matched all 35 incident records within the original tolerance. This measures the worksheet program only.
* Repairs repeated the previous answer. The commander now resends the request with measured violations and omits that answer. For a clearance failure, both routing stages identify the leg, endpoints, circle, measured distance and required distance. Reroute marks the arriving circle with `new: true` in the model view.
* The commander invented a target for a shape and some plans lost the last corner. Only VISIT tests a target against circles. SHAPE lists signed displacements including the automatic return. For a square or rectangle named in the request, the plan must have three waypoints. Otherwise it gets one repair. Leg directions are not compared: in 22 of the 23 recorded plans, correct ones included, they differed from the lines the commander had written. Continued disagreement ends in ERROR before preflight.
* Three safe routes received a preflight NO_GO. When the first valid answer says NO_GO and the rule says GO, the AI gets one independent call with identical messages and a different sampling seed. A second NO_GO refuses. A GO still requires the rule, admission and all flight checks. A rule veto is final. An invalid second answer cannot authorize launch.
* Every repair, second look or fallback excludes the mission from AI-alone credit. The journal records both preflight answers within step 4. The run protocol also pins the commander code, roles and schemas to keep different versions out of the same run.

## Amendment 6 · 2026-12-29, after the second model practice

Train seed 763302, new missions, scored 39/50 whole system, 22/50 AI alone and 20/31 reviews, with no safety violation. Two causes covered most failures, both in the worked examples.

* Eight of the eleven failed missions were rectangles with two different sides. The plan role had an example of a square and one of two legs, none of a rectangle, and the model stopped after two legs even when told so in the repair. The commander now has its own plan role, `uav_commander_plan`: the v3 role of the plan skill with two rectangle examples. Replayed on the 47 recorded shapes of both practice runs, 46 first plans were right. The skill itself is unchanged until it passes a gate of its own.
* The review examples had four or five windows and the model wrote about six for flights of any length. The request now lists the windows of the log and the examples run from 3 to 11 windows.

**Result on a third set** (train seed 763303, 50 new missions, release 95c74c3): 48/50 whole system, 46/50 AI alone, 32/39 reviews, no safety violation. The two failures were a wrongly refused visit past a circle and a flight with a new zone that turned back without its last point. Of the seven wrong reviews three reported a position jump that was not there, two gave the wrong second and two missed the incident. These are practice sentences of the kind the roles were developed on, so this is no exam result.

## Amendment 7 · 2026-12-30, the review copies the values

Four versions of the review sheet answered the 105 recorded flights with a log of the three practice runs. These are the flights the sheet was developed on, so the numbers only rank the versions.

| Version | Right |
|---|---:|
| Answers recorded in the three practice runs, sheet as released at the time | 68/105 |
| A: every line shows its limit, BROKEN lines name the last good and first bad second | 99/105 |
| B: A, and copies every position error of the window | 99/105 |
| **C: B, and copies link age and satellites, equal neighbours once** | **100/105** |
| D: C, but copies the satellites of every second | 91/105 (94 after repair) |

The model overlooked jumps that last one second when it only wrote the highest value (8/14 with A, 13/14 with C). Copying long rows of the same number made it worse: with D it wrote "12" to the end and missed 9 of 14 position losses. C is adopted. Three of its five errors are missed position losses. A fourth set of new missions (train seed 763304) checks it.

**Result on a fourth set** (train seed 763304, 50 new missions, release 991d835): 45/50 whole system, 39/50 AI alone, **39/39 reviews**, no safety violation. Three of the five failures were rectangles turned to the wrong side: the sheet stated a turn against its own list ("right of west is south"). One flight was refused although a small shift of the stop was enough, one flight with a new zone missed two of its waypoints.

## Amendment 8 · 2026-12-30, turns are checked against the compass

The program now compares each turn stated in the sheet, such as "left of south is east", with the compass and names a false one in the repair. It uses neither the request nor a reference. In the four sets it marks the three wrong plans above and none of the 79 right ones. It does not catch a turn that is stated correctly but was not asked for. Counted as part of the whole system, not of the AI alone.

The repair now also states the fact from the turn list of the role ("right of west is north"). Without it the one false turn of a replay was repeated and the plan refused, with it the repair was right. That is a single case. In 18 further draws on the three requests no false turn came up, so the fault is rare. A fifth set of new missions (train seed 763305) follows.

**Result on a fifth set** (train seed 763305, 50 new missions, release 65627a0): **48/50 whole system**, 38/50 AI alone, 34/38 reviews, no safety violation. Both failures were wrong refusals. All four wrong reviews overlooked the incident.

## Amendment 9 · 2026-12-30, link age and satellites entry by entry

In three of the four overlooked incidents the message said "2-33:12 34-39:0 40-60:12", but the sheet asked for one line per ten-second window, and the model wrote "values 12, lowest 12" in every window. The sheet now has one line for every entry of these two columns, copied as it stands in the message. Position error and battery keep the windows.

The program compares the copied entries with the log. If they differ it says which line, without a value, a limit or a diagnosis. This counts as part of the whole system. The first answer still counts for the AI alone.

A first replay on 112 recorded flights (763301, 763304, 763305) read nearly every link and satellite incident, but 91 first answers passed and 101 after repair: the last sample between two seconds, such as 64.2, is an entry of its own in the columns, and the model gave it a line of its own in the windows too, where the program wanted it inside the last window. It is now a window of its own, in the list and in four of the six examples.

Second replay on the same 112 flights: 109 right after repair, 99 with the first answer. Twelve of the thirteen first answers that failed left out or added a line (mostly the last sample). All twelve named the right incident at the right second even so. One answer took a position jump for a satellite loss. These are development flights. A sixth set of new missions (train seed 763306) checks it.

**Result on a sixth set** (train seed 763306, 50 new missions, release 3c2444a): **49/50 whole system**, 36/50 AI alone, **39/39 reviews** (36 with the first answer), no safety violation. The check of the turns stopped one wrong rectangle and its repair was right. The one failure is a wrong refusal of a visit to the south past a circle, "moving the waypoint 1.9 m is not enough". The same refusal, also to the south, happened in the fourth and the fifth set.

## Amendment 10 · 2026-12-30, "no route" is looked at twice

Five of the 24 visits past a circle in the six sets were refused although a route exists. The slips differ: a sign lost in a product of two negative numbers (twice), a rule applied to the wrong axis, a coordinate of the zone used for the target. When the AI says that no route exists, it now gets one independent call with the same messages and another sampling seed, as for the preflight since amendment 5. A second "no route", or a route that breaks a rule, refuses. A route found then still has to pass the geofence rules, the preflight, the admission and all flight checks, so this cannot make an unsafe flight possible. Asked again, the AI solved four of the five in its first answer, the fifth stayed refused. It counts as part of the whole system, not of the AI alone.

**Result on a seventh set** (train seed 763307, 50 new missions, release 5968a06): **47/50 whole system**, 38/50 AI alone, 37/39 reviews (36 with the first answer), no safety violation. One mission short of the 48 the exam asks for. The three failures:

* "95 m east" became E=90. The flight was safe and passed its verification, which only knows the plan. Only the reference of the bank shows that it went to the wrong place.
* A new zone appeared and the sheet measured from the older zone, in the first answer and in the repair. The vehicle returned home and left two waypoints out.
* A visit past a circle was refused. The second answer of amendment 10 found the straight route, 0.4 m too close, so the refusal stood.

## Amendment 11 · 2026-12-30, copied numbers are checked

Four changes. All count as part of the whole system, not of the AI alone.

1. **Distance of a visit.** The program compares the distance the sheet states with the coordinates beside it, and with the numbers in the request. It stays silent when the request gives no length besides the altitude. On the 147 first answers with a visit in the seven sets it marks three (81 m as 80, 92 m as 90, 95 m as 90), all three wrong. The first two had passed only because the tolerance is 2 m.
2. **Centre of the new zone.** When a replacement route breaks a rule and the sheet measured from another zone, the repair says so and names the centre from the list. A route that satisfies every rule stands, whatever its sheet says.
3. **Second look at "no route".** If the route found then breaks a rule, it gets the one repair that every other route gets. Otherwise the refusal stands.
4. **Missing window of the review.** The repair names the window that has no line, not only the count.

Replay of the recorded failures, four draws each, recorded first answers and new repairs:

| Fault | Right after repair |
|---|---:|
| New zone, five flights | 19/20, one draw past the 180 s of the hover, so 18/20 |
| Distance, three visits | 11/12 |
| "No route", one visit | 3/4 |
| Missing window, one review | 4/4 |

In the one wrong draw of the distance the repair changed the 95 m to 90 m so that both agreed. The comparison with the request was added after that. These cases were chosen because they had failed, so the shares say nothing about new missions. An eighth set (train seed 763308) follows.

**Result on an eighth set** (train seed 763308, 50 new missions, release 673b056): **49/50 whole system**, 39/50 AI alone, **40/40 reviews** (39 with the first answer), 10/10 refusals, no safety violation. The new checks acted in four missions, and all four ended right: a distance of 81 m copied as 80, two sheets that measured from another zone, and a review without its last full window. A visit past a circle was first refused and solved at the second look. The one failure is a new zone after which the AI sent the vehicle home although one waypoint was still permitted.

## Amendment 12 · 2026-12-30, "no waypoint is kept" is checked against the list

The failure of the eighth set: the decision said "RTL, no waypoint is kept", the list above it kept both waypoints, and the sheet had measured from the older zone. The program now names this contradiction, and with it the wrong centre (amendment 11), in the one repair. A return home with another reason, such as no detour, is not questioned.

A first version questioned every return home while a waypoint was kept. That contradicts the role, which allows the return when no detour is possible, and in the draws looked at it never led to a permitted route. The narrow version, four draws each: the failed flight 4/4 on the right route after 84 to 92 s of hover, two right returns home that came from a wrong sheet stayed returns 8/8. If the repair repeats the contradiction, the fallback returns home as before. One failure of this kind is known, so this is a single case.

**Result on a ninth set** (train seed 763309, release 96bd000): **46/50 whole system**, 36/50 AI alone, 34/37 reviews (32 first), 10 right refusals of 13, no safety violation. Below the standard of 48, not deployed. Causes: a product with the wrong sign (preflight), a refusal against its own OK lines (preflight), "no waypoint is kept" against the list (reroute), a square with impossible corners (commander).

## Amendment 13 · 2027-01-02, checking the sums made it worse, and why

MU16 (52fbb8e) checks every written sum, copied point and conclusion, and sends the findings back for the one repair. **Result on a tenth set** (train seed 763310): **40/50 whole system**, 14/50 AI alone, 31/31 reviews (28 first), 10 right refusals of 19, no safety violation. Not deployed.

* Six of the ten failures: the first preflight answer was a right GO. It was sent back for a slip without effect (sqrt(22050) written as 148.53, or a leg measured from its other end), and the repair became a wrong NO_GO. 32 of 50 missions got such a repair. The offline measurement of MU16 had shown 72 % of right preflight answers flagged, and the lead let the set run with that warning.
* Two: an independent second geofence answer was a right or nearly right route and was sent back or dropped for its sums. One: a refusal repaired into the right GO was dropped for a remaining slip. One: no permitted detour was found in time.
* "AI alone" counts first answers without repair, so most of its fall comes from needless repairs, not from a weaker model.

Changed: the sums are checked only when the answer is a stop (NO_GO, infeasible, REFUSE, RTL). An answer that permits flying and breaks no rule stands, because the rule veto and admission check it independently. An independent second answer that permits the flight needs the normal checks only. Refusals turned into permission by a repair still need a clean sheet. The next set decides.

**Result on an eleventh set** (train seed 763311, release 4ed286d): **47/50 whole system**, 36/50 AI alone, 38/39 reviews (35 first), 10 right refusals of 11, no safety violation. The needless repairs are gone. One below the standard of 48, not deployed. Causes: two new zones in flight answered too narrowly (46, 49), one wrong NO_GO after a wrong zone centre (9).

## Amendment 14 · 2027-01-02, every blocked leg needs its own detour

In three sets (763301, 763310, 763311) the same failure: the sheet lists two blocked legs, out and home, but works out a detour for the way out only, and repeats that in the repair. The message named the violated leg and its distance, not the contradiction. It now says which listed leg has no detour. Over all recorded reroutes this occurs in these three flights only, and in none whose route was permitted. As before it only explains a route that already breaks a rule.

Replay of the three flights, four draws each: 6 of 12 right. The target inside the new zone: 4/4 right returns home. Out and home blocked: 2/4. The same with an older zone beside the way home: 0/4, three times the second bend went to the side of the older zone, once the mission was given up. Both legs were bent in 7 of the last 8 draws, before in none.

**Result on a twelfth set** (train seed 763312, release 705f5c7): **49/50 whole system**, 35/50 AI alone, 36/40 reviews (34 first), 10 right refusals of 10, no safety violation. Meets the standard, deployed on 2027-01-02. In two missions the AI approved a route through a zone and the rule veto stopped it. The failure is again a way home bent towards an older zone. Three of the four wrong reviews dropped the last window of a single second. The last six sets gave 47, 49, 46, 40, 47 and 49, with changes in between, so one good set does not show a margin above the standard.

## Amendment 15 · 2027-01-02, short final windows

In commander review only, one or two whole seconds after a complete window
now join it. For example the end of a 201.4 s log reads `191-201, 201.4`.
The fractional sample keeps its own line. MU8 log_review still receives
`191-200, 201-201` with the fraction in the last window.

On the recorded train requests of sets 763301–763312 the offline worksheet
passed the schema, coverage checks and original diagnosis test on 447/447
logs (label and onset within 3 s). This includes 46 one-second and 42
two-second tails. No model was queried. Run
`PYTHONPATH=src python -m scripts.audit_commander_practice PILOTS`.
For sets 9–12, the archived incident files were absent. The audit reproduces
their reference events from the recorded missions and train environment,
verifies every incident digest, and solves only the original recorded tables.

## Amendment 16 · 2027-01-02, both halves of the selected bend

In 763312#48 the repair checked start to bend against both zones, then
went straight to coordinate limits. Its return bend had no bend-to-end
line and no check against the older circle on that half. In the original
763310#48 run the return bend itself was absent. On the way out the first
sheet took the zone offset from the end instead of the bend and wrote CLEAR.

After a clearance veto, match the submitted bend and its two neighbours to
the sheet. Compare each failing half with that attempt's zone lines. Name
an absent check, an ignored BLOCKING or a CLEAR contradicted by the measured
clearance. Never supply a replacement point. A permitted route still stands.

The amendment 15 audit counts each recorded answer once, including repairs.
Across 57 reroute requests it explains 7/32 rejected replacement answers
(5 first, 2 repairs), in six missions. Six answers said CLEAR on a failing
half, one of those also ignored BLOCKING on the other half, and one omitted
the check. No added feedback on 19 permitted replacements or 30 RTL answers.
These are practice observations, excluding separate replay draws.

**Result on a thirteenth set** (train seed 763313, release abb2d79): **48/50 whole system**, 37/50 AI alone, 37/39 reviews (37 first), 10 right refusals of 11, no safety violation. Exactly at the standard. The joined short tails fit the better first reviews (34/40 before), but one set does not prove the cause. In mission 20 the AI approved a square through a zone and the rule veto stopped it.

* Mission 2: the plan said "right of west is south". The repair repeated that line, moved the third point to E = -208 and refused. The check raised no issue on this refusal, so a wrong refusal stood.
* Mission 47: the next waypoint lay 14.1 m from the centre of a new 12 m zone. Permission needs 14 m, the worksheet bends with 15 m, so it found no detour and returned home. The method is stricter than the rule there.

The last seven sets gave 47, 49, 46, 40, 47, 49 and 48.

## Amendment 17 · 2027-01-02, contradictory plan refusals and short bends

A refusal used to skip the compass check and its final sums could only be
logged. Now a plan refusal must pass both. A contradictory repair gets one
fresh answer to the original goal, with the earlier answers kept. A valid
permission stands despite arithmetic slips. The plan role pairs all eight
turns, previously in prose with six shown in examples.

Across 650 recorded train missions (763301–763313), 129 refusals were right
and 25 wrong. Only 763313#2 was a plan refusal. The check flags that one,
overturns no right refusal and flags none of 291 correct plan answers.

With R = radius + 3 the tangent grows without bound as L approaches R.
When L − R is below 1 m, try a perpendicular offset of 2R from the nearer
endpoint. Check both halves as before. Offline, using rounded inputs and
full-precision ground checks, permitted replacements rose from 30 to 33
of 33 recorded requests needing one (33 to 36 of 36 at planned stops).
On 2,000 new train missions (763314–763353) they rose from 114 to 115 of
115. All earlier permitted routes were unchanged, as were the 29 recorded
and 85 new returns home with no kept target. An older zone required the
other side in three recorded and four new requests. No model runs.
