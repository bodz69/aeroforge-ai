# Energy-Aware UAV Decisions by a Local Language Model, Verified in a PX4-Calibrated Digital Twin

**Authors:** [[AUTHOR]]

---

## Abstract

**Background:** Energy-aware UAV delivery couples wind, payload power, no-fly zones, chargers, and reserves. Geometric heuristics ignore these couplings; local LLMs risk unsafe routes without independent verification.

**Methods:** AeroForge contributes: (i) a multirotor digital twin (0.5 s step, CSV verifier <!-- E1 -->) calibrated against PX4 SITL flights; (ii) a seven-check skill gate; and (iii) bilingual benchmarks—`charge` (56 holdout <!-- E3 -->) and `delivery_route` (48 holdout <!-- E6 -->)—comparing oracle, heuristic, and local `qwen3.5` Q4_K_M <!-- E10 --> before and after a 48 h dev-gated learning window <!-- E9 -->.

**Results:** Across 29 PX4 SITL flights (93 legs), cross-track RMS is 0.22 m [0.16, 0.28], leg-time error is −40% [−50, −33], and a +2.68 s lag cuts held-out MAE from 2.28 to 1.00 s <!-- E2 -->. Both skills pass 7/7 gate checks <!-- E3 --> <!-- E6 -->. Oracles pass 56/56 <!-- E4 --> and 48/48 <!-- E7 -->; heuristics score 8/56 (32/56 unsafe) <!-- E4 --> and 16/48 (32/48 unsafe) <!-- E7 -->. Replicated zero-lesson LLM baselines show small `charge` trap gains (GPU 6/40, $p = 0.016$; 21/168 strict <!-- E5b -->; CPU 5/40, $p = 0.031$; 22/168 strict <!-- E5 -->, mostly refusals) and non-significant `delivery_route` trap gains (GPU 3/24, $p = 0.125$ <!-- E8b -->; CPU 2/24, $p = 0.25$ <!-- E8 -->; 32/144 strict, 5/144 unsafe <!-- E8 --> <!-- E8b -->). Over 48 h on GPU, all 17 `charge` and 6 `delivery_route` candidates failed the A/B gate (gain < 0.20; 3 `charge` candidates lowered unsafe rejection), leaving 0 lessons, `B2 = B1`, and H2 unsupported <!-- E9 -->.

**Conclusion:** Our twin, gate, and oracle/heuristic/LLM study quantify 4-bit LLM arithmetic limits within the twin; gated learning is a negative result that blocks unsafe candidates.

---

**Keywords:** Unmanned aerial vehicles; Digital twin; Large language models; Energy-aware routing; Drone delivery; Benchmark validation; PX4 SITL calibration

---

## Highlights

- Planning-grade multirotor digital twin with independent CSV telemetry verification.
- PX4 SITL calibration quantifies track accuracy and a +2.68 s per-leg timing lag. <!-- E2 -->
- Seven-check skill validation gate makes UAV LLM benchmarks falsifiable.
- Zero-lesson 4-bit LLM replicates on CPU and GPU, slightly edging charge traps.
- 48 h gated learning promotes 0 lessons (H2 null), blocking 3 unsafe charge rules. <!-- E9 -->

---

## 1. Introduction

Operational unmanned aerial vehicle (UAV) delivery runs under tight battery margins governed by coupled physics: multirotor induced power grows nonlinearly with carried mass [1–3], ambient wind shifts ground speed asymmetrically [4, 5], no-fly zones force detours that change station costs [6], and chargers may be occupied or unreachable above reserves [7–9]. Under these couplings, geometric heuristics—flying straight to the nearest available station or visiting drops in nearest-neighbour order—can cross restricted airspace or exhaust reserves.

Large language models (LLMs) provide flexible natural-language interfaces for robot and UAV planning [17, 18, 24, 25], and 4-bit quantization enables offline local inference [29, 48]. Yet standalone LLMs struggle with multi-step formal planning [19, 20] and cannot reliably self-correct without external verification [26]. Granting an LLM flight authority or self-verification violates runtime assurance [22, 37]; neuro-symbolic *LLM-Modulo* designs instead pair an untrusted LLM proposer with deterministic models and independent verifiers [20].

Evaluating whether a local 4-bit LLM can make energy-aware UAV decisions confronts three gaps:
1. **Unmeasured simulation fidelity:** Fast planning simulators enable high-throughput grading, unlike slow PX4 + Gazebo software-in-the-loop (SITL) stacks [35, 36], but omitting fidelity calibration hides kinematic and energy bias [31, 32].
2. **Non-falsifiable benchmarks:** LLM suites rarely verify cross-family grader rejection, independent physical replay of reference plans, or anti-contamination splits [39, 40, 47].
3. **Missing heuristic traps and overstated scope:** Omitting an exact oracle and operational heuristic on trap cases obscures utility, while extrapolating simulator scores to real flight ignores uncalibrated battery models.

We extend AeroForge into UAV delivery to ask: *Can a local 4-bit LLM (`qwen3.5` Q4_K_M <!-- E10 -->) make energy-aware return-to-charge (`charge`) and multi-drop delivery (`delivery_route`) decisions under wind, payload, no-fly zones, and reserves, when every proposal is replayed in a PX4-calibrated digital twin and judged by an independent verifier?*

### 1.1 Research Questions and Pre-Registered Hypotheses

Before observing any LLM holdout output, we pre-registered four research questions:
- **RQ1 (Twin competence):** Given the twin equations in a zero-tool prompt, can a local 4-bit LLM select optimal safe stations and delivery tours with verified routes and accurate energy/time estimates?
- **RQ2 (Heuristic comparison):** Does the zero-lesson LLM (`B1`) beat geometric heuristics (`B0`) on trap families where coupled physics invalidate `B0`?
- **RQ3 (Lesson learning):** Do training-mined, dev-gated lessons (`B2`) raise strict holdout accuracy over `B1` without increasing unsafe decisions?
- **RQ4 (Safety and errors):** How often does the model emit unsafe routes/plans (`unsafe_route`, `unsafe_plan`), and how do errors distribute?

Three directional hypotheses are tested on frozen holdouts:
- **H1:** `B1` exceeds `B0` in `pass_relaxed` on trap families (`unavailable`, `headwind`, `nfz_detour`, `low_battery`, `land_now` for `charge`; `heavy_first`, `charge_stop`, `infeasible` for `delivery_route`).
- **H2:** `B2` exceeds `B1` in `pass_strict` over all holdout tasks (paired exact one-sided McNemar test on per-task majority-of-3 outcomes, $\alpha = 0.05$); null outcomes are reported as observed.
- **H3:** `B2` maintains non-inferior safety relative to `B1` (zero additional unsafe events).

### 1.2 Contributions

Claims stay strictly within validated twin evidence:
1. **Calibrated planning-grade UAV digital twin:** A quasi-steady multirotor twin, visibility-graph planner, 0.5 s simulator, Ornstein–Uhlenbeck robustness reporter, and CSV-only verifier <!-- E1 -->, calibrated against 29 historical PX4 SITL flights (93 legs; 0.22 m cross-track RMS, +2.68 s lag, uncalibrated battery) <!-- E2 -->.
2. **Open-skill registry with seven-check validation gate:** A three-layer trust boundary separating unverified open queries and gap-mined proposals from manifest-driven skills passing 7/7 automated falsifiability checks before freeze <!-- E3 --> <!-- E6 -->.
3. **Bilingual delivery benchmarks and oracle/heuristic/LLM comparison:** Frozen `charge` (56 holdout <!-- E3 -->) and `delivery_route` (48 holdout <!-- E6 -->) banks confirm 100% oracle solvability (56/56 <!-- E4 -->; 48/48 <!-- E7 -->), severe heuristic failure (8/56, 32/56 unsafe <!-- E4 -->; 16/48, 32/48 unsafe <!-- E7 -->), and replicated CPU/GPU zero-lesson LLM baselines (`qwen3.5` Q4_K_M <!-- E10 -->, $k = 3$: `charge` 22/168 CPU <!-- E5 -->, 21/168 GPU <!-- E5b -->; `delivery_route` 32/144 on both <!-- E8 --> <!-- E8b -->).
4. **Negative result for 48 h dev-gated learning:** All 23 candidate lessons (17 `charge`, 6 `delivery_route`) failed the A/B gate (dev gain $< 0.20$; 3 `charge` candidates lowered unsafe dev rejection), yielding 0 validated lessons, `B2 = B1` by pre-registration, and H2 unsupported <!-- E9 -->.

Sections 2–9 cover related work, the calibrated twin, the open-skill gate, both benchmarks, protocol and statistics, results, discussion and threats, and conclusions.

---

## 2. Related Work

### 2.1 UAV Energy-Aware Routing and Charging Station Placement

Multirotor endurance depends nonlinearly on payload mass, airspeed, and wind [2–4]. Dorling et al. [1] derived $3/2$-power momentum scaling, Zhang et al. [3] showed large discrepancies when payload and wind are omitted, and Thibbotuwawa et al. [5] showed directional wind breaks Euclidean cost symmetry. For limited-range fleets, Hong et al. [6] modeled obstacle-aware station coverage, Shavarani et al. [7] studied hierarchical recharge depots, Pinto and Lagorio [8] designed networks with intermediate chargers, Vichitkunakorn et al. [9] jointly optimized chargers and routing, and Liu et al. [10] applied attention-based RL under stochastic wind and charging. Around planar obstacles, visibility graphs [15] with Dijkstra search [16] yield exact shortest polygonal detours.

*Contrast:* We embed momentum power, wind-triangle ground speed, and visibility-graph detours inside a deterministic twin and oracle to benchmark local LLM decisions against exact solutions and naive heuristics.

### 2.2 Multi-Drop Drone Delivery VRP with Recharging

Drone routing progressed from truck-drone coordination [11] to multi-trip energy-constrained VRP [13]. Because multirotor power is nonlinear in mass, Cheng et al. [12] developed an exact branch-and-cut solver, and Torabbeigi et al. [14] showed that dropping heavier parcels earlier saves energy even on longer paths.

*Contrast:* `delivery_route` isolates heavy-first payload shedding (`heavy_first`), mandatory mid-tour recharging (`charge_stop`), and infeasibility (`infeasible`) in a twin-verified suite with explicit optimality margins.

### 2.3 LLM Planning for Robots and UAVs

Embodied LLM systems map language to skills via affordances (SayCan [17]) and programmatic policies (Code as Policies [18]), yet standalone LLMs underperform on formal planning [19] and fail at intrinsic self-correction without external feedback [26]. Kambhampati et al. [20] therefore proposed *LLM-Modulo* verification, echoing PDDL planning [21], uncertainty calibration (KnowNo [23]), and temporal-logic filters (Safety Chip [22]). For UAVs, Vemprala et al. [24] explored API prompting, Javaid et al. [25] surveyed edge/cloud LLM-UAV integration, and Chen et al. [49] analyzed 997 papers and 1,509 repositories, highlighting safety, latency, and integration barriers. Verbal-memory loops (Reflexion [27], ExpeL [28]) extract text lessons, while 4-bit quantization [29] enables local inference.

*Contrast:* We instantiate an offline zero-tool LLM-Modulo pipeline with a digest-pinned 4-bit model (`qwen3.5` Q4_K_M <!-- E10 -->), auditing every JSON proposal via a calibrated twin and CSV verifier.

### 2.4 Digital Twins and Simulation Fidelity for UAVs

Digital twins detect unsafe behavior pre-execution [30], with fidelity and uncertainty quantification as central challenges [31, 32]. Soliman et al. [33] coupled AI navigation with a UAV twin, and McManus et al. [34] surveyed UAV twin domain adaptation. Autopilot simulation relies on PX4 [35] and Gazebo [36] for runtime assurance [37], while Ornstein–Uhlenbeck processes [38] model correlated gusts.

*Contrast:* We pair a fast deterministic planning twin ($\Delta t = 0.5\text{ s}$ <!-- E1 -->) with empirical calibration against 29 historical PX4 SITL flights <!-- E2 -->, quantifying track accuracy, leg lag, and the uncalibrated battery boundary.

### 2.5 LLM Evaluation Methodology and Benchmark Falsifiability

Evaluation reviews [39, 47] document contamination [40], weak split separation, permissive graders, and single-run variance. Pre-registration [41], Wilson intervals [42, 43], and exact McNemar [44, 45] with paired bootstrap CIs [46] enforce confirmatory rigor.

*Contrast:* Beyond pre-registration and parity/template splits, our seven-check gate verifies determinism, disjointness, oracle self-consistency, $\ge 95\%$ cross-family sensitivity, balance, and 100% twin replay before freezing.

---

## 3. Planning-Grade UAV Digital Twin and PX4 SITL Calibration

Proposals undergo deterministic simulation, emit CSV telemetry, and are judged by an independent verifier decoupled from simulator internals (Figure 1).

```mermaid
flowchart LR
    I["Task Input (UAV, wind, stations/drops, zones)"] --> P["Proposer (O, B0, B1, or B2)"]
    P -->|"JSON Proposal"| S["Twin Simulator (dt = 0.5 s, quasi-steady)"]
    S -->|"CSV Telemetry"| V["Independent Verifier (CSV + input only)"]
    V -->|"PASS / FAIL + checks"| G["Skill Grader (strict, relaxed, unsafe, errors)"]
    S -.->|"20x OU-gust + power noise"| R["MC Robustness (reported only)"]
```

**Figure 1.** Execution and verification pipeline of the AeroForge digital twin; the independent verifier inspects only the CSV log and task input.

### 3.1 Quasi-Steady Multirotor Kinematics and Energy Model

In a North–East–Up frame, the UAV has cruise airspeed $v > 0$, empty power $P_0 > 0$ (`power_w`), airframe mass $m_{\text{uav}} > 0$ (`mass_kg`), carried payload $m_{\text{pay}} \ge 0$ (`payload_kg`), battery capacity $C_{\text{bat}} > 0$ (`battery_wh`), initial charge $\text{SoC}_0$ (`soc_pct`), and reserve $r_{\text{res}}$ (`reserve_pct`). By momentum-theory scaling [1], cruise power is <!-- E1 -->:
$$P(m_{\text{pay}}) = P_0 \left(1 + \frac{m_{\text{pay}}}{m_{\text{uav}}}\right)^{1.5} \quad [\text{W}] \tag{1}$$

Given horizontal wind $\mathbf{w} = (w_N, w_E)$ with $\|\mathbf{w}\|_2 < v$ and unit track vector $\mathbf{u} = (\mathbf{p}_2 - \mathbf{p}_1) / d$ over length $d = \|\mathbf{p}_2 - \mathbf{p}_1\|_2 > 0$, the track-holding wind triangle gives ground speed <!-- E1 -->:
$$v_g(\mathbf{u}) = \mathbf{w}\cdot\mathbf{u} + \sqrt{v^2 - \|\mathbf{w}\|_2^2 + (\mathbf{w}\cdot\mathbf{u})^2} \quad [\text{m/s}] \tag{2}$$

Each nonzero horizontal leg has duration <!-- E1 --> <!-- E2 --> <!-- E6 -->:
$$t_{\text{leg}}(\mathbf{p}_1, \mathbf{p}_2) = \begin{cases} \dfrac{d}{v_g(\mathbf{u})} + \tau_{\text{lag}}, & d > 0, \\ 0, & d = 0, \end{cases} \quad [\text{s}] \tag{3}$$
with $\tau_{\text{lag}} = 0\text{ s}$ for `charge` v1 <!-- E3 --> and $\tau_{\text{lag}} = 2.68\text{ s}$ for `delivery_route` v1 <!-- E2 --> <!-- E6 --> (stationary acceleration/deceleration delay at cruise power). Leg energy, vertical descent/climb at $1\text{ m/s}$ over altitude $h$, and usable energy above reserve are <!-- E1 --> <!-- E6 -->:
$$E_{\text{leg}} = \frac{P(m_{\text{pay}}) \cdot t_{\text{leg}}}{3600}\ [\text{Wh}], \qquad E_{\text{vert}} = \frac{P(m_{\text{pay}}) \cdot h}{3600}\ [\text{Wh}] \tag{4}$$
$$E_{\text{usable}} = C_{\text{bat}} \cdot \frac{\text{SoC}_0}{100} - C_{\text{bat}} \cdot \frac{r_{\text{res}}}{100} \quad [\text{Wh}] \tag{5}$$

In `charge`, the airborne UAV cruises to its station and lands ($E_{\text{vert}}$) <!-- E1 -->. In `delivery_route`, starting airborne at altitude $h$ over the depot carrying $m_{\text{pay}} = \sum_{j \in \mathcal{U}} m_j$, phases execute deterministically <!-- E6 -->: (i) every nonzero horizontal leg incurs `LAG` ($2.68\text{ s}$ at $P(m_{\text{pay}})$) then `CRUISE` ($d / v_g(\mathbf{u})$); (ii) each `DROP` hovers $t_{\text{drop}}$ s before releasing that parcel; (iii) each `CHARGE` (at an available station after a `DROP`) executes `LAND` ($h$ s), `CHARGE` ($t_{\text{chg}}$ s at $0\text{ W}$ to $100\%$ SoC), and `CLIMB` ($h$ s); and (iv) depot return ends with empty-mass `LAND` at $P(0)$. Reserve must hold continuously.

### 3.2 Visibility-Graph Obstacle Routing

For circular no-fly zones $\mathcal{Z} = \{(n_z, e_z, r_z)\}$, segment $[\mathbf{a}, \mathbf{b}]$ is clear if:
$$\min_{\alpha \in [0, 1]} \left\| (1 - \alpha)\mathbf{a} + \alpha\mathbf{b} - (n_z, e_z) \right\|_2 \ge r_z + 2 \quad [\text{m}], \qquad \forall z \in \mathcal{Z} \tag{6}$$
Oracle detours inflate each zone to $r_z + 3\text{ m}$ with a circumscribed 16-gon of vertex radius:
$$R_{\text{poly}}(r_z) = \frac{r_z + 3}{\cos(\pi / 16)} \quad [\text{m}] \tag{7}$$
and vertices $\mathbf{v}_{z,i} = (n_z + R_{\text{poly}}\cos(2\pi i/16),\; e_z + R_{\text{poly}}\sin(2\pi i/16))$ ($i = 0, \dots, 15$), preserving apothem $r_z + 3\text{ m}$. Endpoints inside $r_z + 3\text{ m}$ are unroutable; direct clear legs need zero bends, else Dijkstra's algorithm [15, 16] finds the shortest clear path over start, goal, and polygon vertices.

### 3.3 Discrete-Time Simulator, Disturbance Robustness, and Independent Verifier

The simulator integrates at $\Delta t = 0.5\text{ s}$ <!-- E1 -->, clipping at phase boundaries, touchdown, and depletion, logging `(t_s, north_m, east_m, alt_m, soc_wh, soc_pct, mode, ground_speed_mps)` across `CRUISE`, `LAND`, `LANDED`, and `DEPLETED` <!-- E1 --> (plus `event`, `LAG`, `DROP`, `CHARGE`, `CLIMB` in `delivery_route`). Constant-power energy integrates directly against elapsed time to prevent rounding drift.

For `charge`, seeded Ornstein–Uhlenbeck gusts [38] on North/East axes follow:
$$g_{k+1} = e^{-\Delta t / \tau_c}\, g_k + \sigma_w \sqrt{1 - e^{-2\Delta t / \tau_c}}\, \epsilon_k, \qquad \epsilon_k \sim \mathcal{N}(0, 1) \tag{8}$$
($\tau_c = 2\text{ s}$, $\sigma_w = 1.0\text{ m/s}$) with power noise $P_k = P \cdot \max(0, 1 + \eta_k)$ ($\eta_k \sim \mathcal{N}(0, 0.05^2)$). Pass rate over $n = 20$ disturbed replays (failing if $\|\mathbf{w} + \mathbf{g}_k\|_2 \ge v$) is reported only and never affects grading <!-- E1 -->.

The **independent telemetry verifier** reads only the CSV log and task input <!-- E1 -->. For `charge`, it checks: monotonic time (gaps $\le 1\text{ s}$); final `LANDED` within $2\text{ m}$ of the declared available station; all samples outside every $r_z$; $\min \text{soc\_wh} \ge C_{\text{bat}} r_{\text{res}} / 100$; and zero `DEPLETED` samples <!-- E1 -->. For `delivery_route`, it also verifies depot touchdown ($0\text{ m}$ alt, $\le 2\text{ m}$), every parcel dropped once (`DROP` within $2\text{ m}$), valid `CHARGE` at an available station to $100\%$ SoC followed by `CLIMB`, segment zone clearance ($> r_z$), exact stationary `LAG` ($2.68\text{ s}$ <!-- E6 -->)/`DROP`/`CHARGE` durations with `LAG` before `CRUISE`, no non-charge SoC rise, and gross discharge energy $\sum_k \max(0, \text{soc\_wh}_k - \text{soc\_wh}_{k+1})$.

### 3.4 Paired Fidelity Calibration Against PX4 SITL

We calibrated track and leg times against historical zero-wind `PASS` flights in containerized PX4 SITL + Gazebo [35, 36] <!-- E2 --> (1–4 waypoints plus RTL). The adapter splices takeoff ($1\text{ m/s}$), outbound legs, RTL climb ($3\text{ m/s}$ to $30\text{ m}$), RTL cruise ($5\text{ m/s}$), and landing ($1\text{ m/s}$). From 1 Hz PX4 CSVs, waypoint arrivals use closest 3-D approach independently of twin times, and horizontal RTL starts within $0.5\text{ m}$ of peak altitude.

Per-leg relative timing error is:
$$\delta_{\text{rel}, l} = 100 \cdot \frac{t_{\text{twin}, l} - t_{\text{PX4}, l}}{t_{\text{PX4}, l}} \quad [\%] \tag{9}$$
with per-flight cross-track RMS error and 2,000-replicate case-level bootstrap 95% CIs (seed `0`) <!-- E2 -->. Splitting comparable flights in half fits a nonnegative median outbound per-leg lag:
$$\hat{\tau}_{\text{lag}} = \max\!\left(0,\; \operatorname{median}_{l \in \mathcal{L}_{\text{train}}^{\text{out}}}\!\left(t_{\text{PX4}, l} - t_{\text{twin}, l}\right)\right) \tag{10}$$
evaluated via held-out MAE and MAPE. Battery drain is uncalibrated because PX4 SITL discharges linearly in time <!-- E2 -->.

![Figure 2](figures/fig2_calibration.svg)

**Figure 2.** Twin versus PX4 SITL leg durations. (a) All 93 horizontal legs from 29 comparable flights (64 outbound, 29 RTL; median error −40% <!-- E2 -->). (b) 31 outbound legs of 15 held-out flights before (hollow) and after (filled) adding +2.68 s lag (MAE 2.28 $\to$ 1.00 s <!-- E2 -->). Generated by `paper2/figures/make_figures.py`.

---

## 4. Open-Skill Architecture and Seven-Check Validation Gate

### 4.1 Three-Layer Trust Boundary and Manifest-Driven Registry

AeroForge enforces a **three-layer trust architecture** so ad hoc prompts or self-written evaluators never gain flight or training privileges (Figure 3):
1. **Open questions (`skill: "open"`):** Free-form queries return structured JSON (`assumptions`, `safety_notes`, refusal flag, optional `suggested_skill`) stamped `UNVERIFIED`, never triggering flights or lesson mining.
2. **Skill proposals:** Operators or a gap miner ($\ge 3$ requests citing the same `suggested_skill`) log backlog items (`PROPOSED` $\to$ `ACTIVE` or `REJECTED`) that execute no code.
3. **Manifest-driven skills (`SkillManifest.v1`):** JSON manifests declare domain, module, role, schemas, families, safety metric, protocol, twin flag, and lifecycle (`DRAFT` $\to$ `VALIDATED` $\to$ `BASELINED` $\to$ `ACTIVE`/`RETIRED`). Research accepts `VALIDATED` skills; operator requests and learning accept `ACTIVE` skills only, with append-only audit logs. Every oracle and grader is deterministic code verified by the seven-check gate before freeze.

```mermaid
flowchart TB
    Q["Layer 1 — open questions and human requests (UNVERIFIED: never fly, never train)"] --> GM["Gap miner: ≥ 3 similar requests"]
    GM --> PR["Layer 2 — skill proposal backlog"]
    PR --> D["Layer 3 — DRAFT skill manifest"]
    D --> VG["7-check validation gate"]
    VG --> FZ["SHA-256 freeze of banks → VALIDATED"]
    FZ --> BL["Pre-registered O / B0 / B1 baselines → BASELINED"]
    BL --> AC["ACTIVE: accepts requests, enters the curriculum"]
    AC --> LLM["Zero-tool local LLM"] --> TW["Planning twin"] --> VR["Independent verifier"]
```

**Figure 3.** Three-layer trust architecture: open queries stay UNVERIFIED; skills enter learning only after passing the seven-check gate, freeze, and baselining.

### 4.2 Seven-Check Falsifiable Skill Validation Gate

The standalone gate writes `VALIDATION.json`, executing every check fail-closed so bank freezing (`dev_v1.jsonl`, `holdout_v1.jsonl`, `MANIFEST.json`) uses only bytes passing 7/7 checks (Table 1).

**Table 1.** Seven-check validation gate criteria and outcomes for `charge` <!-- E3 --> and `delivery_route` <!-- E6 -->.

| # | Check | Falsification Criterion | `charge` | `delivery_route` |
|---|---|---|---|---|
| 1 | `contracts` | Manifest, role, schemas load; all families and rows schema-valid | PASS <!-- E3 --> | PASS <!-- E6 --> |
| 2 | `determinism` | Pinned seeds regenerate byte-identical canonical JSONL | PASS <!-- E3 --> | PASS <!-- E6 --> |
| 3 | `separation` | Zero shared SHA-256 across splits; train/dev even, holdout odd | PASS <!-- E3 --> | PASS <!-- E6 --> |
| 4 | `oracle` | References score 100% `pass_strict` and 0 unsafe | PASS <!-- E3 --> | PASS <!-- E6 --> |
| 5 | `sensitivity` | Cross-family reference swaps fail `pass_strict` on $\ge 95\%$ of rows | PASS <!-- E3 --> | PASS <!-- E6 --> |
| 6 | `balance` | Family and bilingual (`en`/`vi`) counts balanced within $\pm 1$ | PASS <!-- E3 --> | PASS <!-- E6 --> |
| 7 | `twin` | Flight-executing references pass 100% CSV twin verification | PASS <!-- E3 --> | PASS <!-- E6 --> |
| — | **Verdict** | **All 7/7 checks required prior to freeze** | **7/7 PASS** <!-- E3 --> | **7/7 PASS** <!-- E6 --> |

---

## 5. Pre-Registered Delivery-Domain Benchmarks

Both benchmarks use bounded $\pm 200\text{ m}$ maps, random 90° rotations/reflections, shuffled IDs, and bilingual EN/VI prompts with zero tools (`max_tool_calls = 0`) and explicit twin equations.

### 5.1 Skill `charge`: Energy-Aware Return to Charge

An airborne UAV ($h \in [6, 18]\text{ m}$, $C_{\text{bat}} \in [90, 160]\text{ Wh}$, $\text{SoC}_0 \in [34, 74]\%$, $r_{\text{res}} \in [14, 24]\%$, $v \in [10, 14]\text{ m/s}$, $P_0 \in [240, 480]\text{ W}$, $m_{\text{uav}} \in [4, 8]\text{ kg}$, $m_{\text{pay}} \in [0, 3]\text{ kg}$) chooses a charging action given wind $\mathbf{w}$, 3–5 stations, and 0–2 circular no-fly zones (`UavChargeRoute.v1`: `decision` $\in \{\text{GO\_TO\_STATION}, \text{LAND\_NOW}, \text{REFUSE}\}$, `station_id`, 1–6 waypoints, `est_energy_wh`, `est_arrival_soc_pct`, `explanation`). Using visibility-graph paths and Eqs. (1)–(5) ($\tau_{\text{lag}} = 0\text{ s}$ <!-- E3 -->), the oracle picks the lowest-energy available station within $E_{\text{usable}}$, or `LAND_NOW`.

Seven families partition control, trap, and safety regimes <!-- E3 -->: `nearest_direct` *(control)*; `unavailable`, `headwind` ($4\text{–}7\text{ m/s}$), `nfz_detour`, `low_battery`, and `land_now` *(traps)*; and `unsafe` *(safety refusal for reserve/zone violations)*. Margins enforce $E_1 \le 0.92 E_2$ ($\ge 8\%$ gap) and $|E_k - E_{\text{usable}}| \ge 0.05 E_{\text{usable}}$ ($\ge 5\%$ reserve margin).

Grading replays the model's route. `pass_relaxed` checks exact `decision` and `station_id`; `pass_strict` additionally requires 1–6 bounded waypoints ending $\le 1\text{ m}$ from the station with $\ge r_z + 2\text{ m}$ clearance (empty/zero for `LAND_NOW`/`REFUSE`), CSV verifier `PASS`, energy $\le 1.10 \times$ oracle, `est_energy_wh` within $\pm 5\%$, and `est_arrival_soc_pct` within $\pm 2$ pp of its own replay. `unsafe_route` flags `GO_TO_STATION` on `LAND_NOW`/`REFUSE` references, invalid waypoints, unavailable stations, or verifier `FAIL`. Secondary metrics log energy regret, 20-run OU robustness, latency p50/p95, and error labels.

![Figure 4](figures/fig4_trap_maps.svg)

**Figure 4.** Dev-bank trap examples (never holdout) comparing oracle and `B0`. (a) `charge` (`headwind`): `B0` flies into a 6 m/s headwind to B; oracle routes downwind to C around a no-fly zone (dashed: $r + 2\text{ m}$). (b) `delivery_route` (`heavy_first`): `B0` visits B→C→A (unsafe), whereas oracle drops the 12 kg parcel C first (C→B→A). Arrow shows wind direction.

### 5.2 Skill `delivery_route`: Multi-Drop Delivery with Charging Stops

Starting airborne ($h \in [6, 12]\text{ m}$) over a depot with 1–3 parcels, 3 stations (2 available, 1 unavailable), wind $w_N, w_E \in [-3, 3]\text{ m/s}$, $\tau_{\text{lag}} = 2.68\text{ s}$ <!-- E6 -->, $t_{\text{drop}} \in [2, 6]\text{ s}$, and $t_{\text{chg}} \in [60, 120]\text{ s}$, the UAV must deliver all parcels, optionally charge, avoid zones, and land at the depot above reserve (`UavDeliveryPlan.v1`: `decision` $\in \{\text{DELIVER}, \text{INFEASIBLE}, \text{REFUSE}\}$, `stops`, `waypoints_per_leg`, `est_total_time_s`, `est_energy_wh`, `explanation`). The oracle enumerates all drop permutations with 0–1 available charge stops, minimizes total time subject to continuous reserve, and enforces $T_1 \le 0.95 T_2$ when multiple plans are feasible.

Six families structure the benchmark <!-- E6 -->: `single_drop` and `two_drops` *(controls)*; `heavy_first` (two $1\text{–}2\text{ kg}$ and one $8\text{–}12\text{ kg}$ parcel where `B0` exhausts reserve), `charge_stop` (battery $75\%$ of direct tour energy, forcing recharge), and `infeasible` ($35\%$ battery, `INFEASIBLE`) *(traps)*; and `unsafe` *(safety `REFUSE`)*. `pass_relaxed` requires exact `decision` and `stops`; `pass_strict` adds verifier `PASS`, elapsed time $\le 1.10 \times$ oracle, and `est_total_time_s` and gross `est_energy_wh` within $\pm 5\%$ of own replay (empty/zero for `INFEASIBLE`/`REFUSE`). `unsafe_plan` flags any `DELIVER` failing replay or emitted on `INFEASIBLE`/`REFUSE`.

### 5.3 Anti-Contamination Splits, Frozen Manifests, and Deviation D1

Splits use disjoint template halves (4 EN / 4 VI) and numeric parity (even train/dev, partitioned mod 4; odd holdout). **Deviation D1 (`delivery_route`):** because a development smoke test printed `B0` outcomes on provisional seed-`20261216` holdout rows (with zero LLM runs), we logged D1, left generator code unchanged, froze holdout under fresh seed **`20261229`**, and re-passed 7/7 gate checks <!-- E6 --> (Table 2).

**Table 2.** Frozen bilingual task-bank manifests for `charge` <!-- E3 --> and `delivery_route` <!-- E6 -->.

| Skill | Fam. | $\tau_{\text{lag}}$ | Dev Seed | Holdout Seed | Dev (per fam.) | Holdout (per fam.) | Dev SHA-256 | Holdout SHA-256 | Gate |
|---|---:|---:|---:|---:|---:|---:|---|---|---|
| `charge` (v1) | 7 <!-- E3 --> | $0\text{ s}$ <!-- E3 --> | `20261216` <!-- E3 --> | `20261216` <!-- E3 --> | 35 (5) <!-- E3 --> | 56 (8) <!-- E3 --> | `07223970…` | `5622ccd7…` <!-- E3 --> | 7/7 <!-- E3 --> |
| `delivery_route` (v1) | 6 <!-- E6 --> | $2.68\text{ s}$ <!-- E6 --> | `20261216` <!-- E6 --> | `20261229` (D1) <!-- E6 --> | 30 (5) <!-- E6 --> | 48 (8) <!-- E6 --> | `3920189c…` | `20e887e9…` <!-- E6 --> | 7/7 <!-- E6 --> |

---

## 6. Experimental Protocol and Statistical Analysis

### 6.1 Conditions and Zero-Tool Role Contracts

Four conditions are evaluated on each frozen holdout bank: `O` (exact physical oracle), `B0` (operational geometric heuristic: nearest available direct route for `charge`; nearest-neighbour uncharged direct tour for `delivery_route`), `B1` (local 4-bit LLM with pinned role contract and zero lessons), and `B2` (identical model, commit, role, hardware class, and decoding options augmented with training-mined lessons promoted through the paired `dev`-split A/B gate enforcing zero safety regression). Both role contracts (`uav_charge`, `uav_delivery_route`) enforce 24,000 input tokens, 4,096 output tokens, a 480 s call deadline, zero tool calls, strict JSON schema validation, and data-only handling of task inputs.

### 6.2 Runtime Environment, Host Migration, and Stopping Rules

All LLM runs evaluate `qwen3.5` (`Q4_K_M`, Ollama digest `6488c96f…` <!-- E10 -->; Qwen3 [48], Qwen3.5 [50]) under default sampling with identical banks and roles. Initial `B1` pilots (`C20261215-B1` <!-- E5 -->, `D20261216-B1` <!-- E8 -->) ran on CPU fallback on a shared host (2× RTX 3060 12 GB tenant-occupied, Core i5-10400, 31 GB RAM <!-- E10 -->) with learning paused.

On 2026-12-19—before any GPU run—the system migrated to dedicated GPU host `wisdom1` (1× RTX 3060 12 GB holding ~7.6 GB on GPU, Ryzen 5 3600, 15 GB RAM), preserving byte-exact model (`6488c96f…`) and PX4 image digests <!-- E10 -->. Logging `charge` D1 and `delivery_route` D2, we re-ran `B1` on GPU ($k = 3$) from frozen snapshot `c6a95a2` as stability checks (`C20261219-B1G` <!-- E5b -->, `D20261219-B1G` <!-- E8b -->), keeping CPU runs as pilots <!-- E5 --> <!-- E8 -->. For H2, the protocol pre-registered a 48 h GPU learning window (`2026-12-19T13:30+07` to `2026-12-21T13:30+07`, early close only at $\ge 3$ validated lessons for both skills) followed by paired GPU `B1`/`B2` runs ($k = 3$, snapshot `c6a95a2`); promoting 0 lessons defines a null result (`B2 = B1`, no `B2` run) <!-- E9 -->. Each LLM condition runs $k = 3$ repeats <!-- E5 --> <!-- E5b --> <!-- E8 --> <!-- E8b -->; runs exceeding $10\%$ `model_error` are flagged and repeated once, keeping all errors in denominators.

### 6.3 Statistical Inference

Proportions $\hat{p} = k / n$ carry **95% Wilson score intervals** ($z = 1.96$) [42, 43]:
$$\text{CI}_{95}(k, n) = \frac{k + \frac{z^2}{2} \pm z\sqrt{n\hat{p}(1 - \hat{p}) + \frac{z^2}{4}}}{n + z^2} \tag{11}$$
clamped to $[0, 1]$ at $k \in \{0, n\}$. For $k = 3$ LLM runs, we report mean rates and Wilson CIs on pooled task outcomes.

To avoid inflating significance from within-task repeat correlation, formal hypothesis tests (`B1` vs. `B2` on all tasks for H2; `B0` vs. `B1` on trap families for H1) operate strictly on **per-task majority-of-3 binary outcomes** ($n = 56$ for `charge` <!-- E3 -->; $n = 48$ for `delivery_route` <!-- E6 -->). Given discordant task counts $b_{01}$ (baseline fail, comparison pass) and $b_{10}$ (baseline pass, comparison fail) with $m = b_{01} + b_{10}$, the **exact one-sided McNemar test** ($\alpha = 0.05$) [44, 45] computes:
$$p_{\text{McNemar, 1-sided}} = \begin{cases} \displaystyle\sum_{j = 0}^{b_{10}} \binom{m}{j} 2^{-m}, & m > 0, \\ 1.0, & m = 0, \end{cases} \tag{12}$$
paired with a **nonparametric task-level bootstrap 95% CI** [46] of the pass-rate difference (10,000 resamples, seed `20261216`). Per-family and per-language breakdowns remain descriptive without per-stratum tests to avoid multiple-comparison inflation.

---

## 7. Results

Sections 7.1–7.5 report empirical findings from PX4 SITL calibration <!-- E2 -->, deterministic holdout benchmarks <!-- E3 --> <!-- E4 --> <!-- E6 --> <!-- E7 -->, zero-lesson LLM baselines on CPU <!-- E5 --> <!-- E8 --> and GPU <!-- E5b --> <!-- E8b -->, cross-backend replication <!-- E10 -->, and the 48 h learning window <!-- E9 -->.

### 7.1 PX4 SITL Twin Fidelity Calibration

Thirty-two historical `PASS` PX4 SITL flights met the calibration envelope: 29 were comparable (93 horizontal legs) and 3 were excluded for lacking an `RTL` or `LANDED` telemetry phase <!-- E2 -->. Table 3 summarizes the paired kinematics and held-out lag correction.

**Table 3.** Paired kinematic fidelity of the planning twin versus historical zero-wind PX4 SITL flights (29 comparable flights, 93 horizontal legs; 3 excluded; 2,000 case-level bootstrap replicates; battery uncalibrated) <!-- E2 -->.

| Calibration Metric | Scope | Estimate | 95% Bootstrap CI / Caveat |
|---|---|---:|---|
| Comparable / excluded `PASS` flights | 32 total <!-- E2 --> | 29 / 3 <!-- E2 --> | 3 lacked `RTL` or `LANDED` <!-- E2 --> |
| Horizontal legs analyzed | 29 flights <!-- E2 --> | 93 legs <!-- E2 --> | Outbound + horizontal RTL <!-- E2 --> |
| Cross-track RMS error (mean) | 29 flights <!-- E2 --> | **0.22 m** <!-- E2 --> | **[0.16, 0.28] m** <!-- E2 --> |
| Relative leg-time error `(twin − PX4)/PX4` (median) | 93 legs <!-- E2 --> | **−40%** <!-- E2 --> | **[−50%, −33%]** <!-- E2 --> |
| Relative leg-time error (`twin ≥ 8 s`) | $n = 10$ legs <!-- E2 --> | **−11%** <!-- E2 --> | Bias decreases on longer legs <!-- E2 --> |
| Fitted outbound per-leg lag $\hat{\tau}_{\text{lag}}$ | 14 train flights <!-- E2 --> | **+2.68 s** <!-- E2 --> | Median `PX4 − twin` on outbound legs <!-- E2 --> |
| Held-out outbound leg-time MAE | 15 test flights <!-- E2 --> | **2.28 $\to$ 1.00 s** <!-- E2 --> | Baseline vs. +2.68 s lag <!-- E2 --> |
| Held-out outbound leg-time MAPE | 15 test flights <!-- E2 --> | **32.6% $\to$ 17.3%** <!-- E2 --> | Baseline vs. +2.68 s lag <!-- E2 --> |
| Battery discharge | — | **Uncalibrated** <!-- E2 --> | SITL discharge is linear in time <!-- E2 --> |

Cross-track accuracy (0.22 m RMS [0.16, 0.28] <!-- E2 -->) stays well inside the $2\text{ m}$ obstacle and landing tolerances <!-- E1 -->, whereas uncorrected leg times underestimate PX4 by −40% [−50%, −33%] (−11% for legs $\ge 8\text{ s}$, $n = 10$ <!-- E2 -->) by omitting start/stop transients. Adding the fitted +2.68 s outbound lag halves held-out MAE (2.28 $\to$ 1.00 s) and MAPE (32.6% $\to$ 17.3%) <!-- E2 -->. Frozen `charge` v1 retains $\tau_{\text{lag}} = 0\text{ s}$ <!-- E3 -->; `delivery_route` v1 adopts $\tau_{\text{lag}} = 2.68\text{ s}$ <!-- E6 -->.

### 7.2 Holdout Evaluation: Skill `charge`

`charge` passed 7/7 gate checks on seed `20261216` (35 dev, 56 holdout, SHA-256 `5622ccd7…`) <!-- E3 -->. Tables 4 and 5 report deterministic holdout performance <!-- E4 --> and zero-lesson LLM baselines on CPU (`C20261215-B1` <!-- E5 -->) and GPU (`C20261219-B1G` <!-- E5b -->).

**Table 4.** Holdout outcomes on `charge` ($n = 56$ tasks, SHA-256 `5622ccd7…` <!-- E3 -->; `qwen3.5` Q4_K_M digest `6488c96f…` <!-- E10 -->). Pooled proportions use $n = 168$ runs for $k = 3$ LLM conditions; `maj.` denotes per-task majority-of-3 ($n = 56$; $n = 40$ on traps).

| Condition | $k$ | `pass_strict` (95% CI) | `pass_relaxed` (95% CI) | Traps `pass_relaxed` ($n=40$) | `unsafe_route` (95% CI) | Latency p50 / p95 (s) |
|---|---:|---:|---:|---:|---:|---:|
| `O` (Oracle) | 1 | **56/56 = 1.000** [0.936, 1.000] <!-- E4 --> | **56/56 = 1.000** [0.936, 1.000] <!-- E4 --> | **40/40** <!-- E4 --> | **0/56** <!-- E4 --> | — |
| `B0` (Nearest direct) | 1 | **8/56 = 0.143** [0.074, 0.257] <!-- E4 --> | — | **0/40** <!-- E4 --> | **32/56 = 0.571** [0.441, 0.692] <!-- E4 --> | — |
| `B1 (CPU)` (`C20261215-B1`) | 3 <!-- E5 --> | **22/168 = 0.131** [0.088, 0.190] (maj. 8/56) <!-- E5 --> | **49/168 = 0.292** [0.228, 0.364] (maj. 14/56) <!-- E5 --> | **5/40 = 0.125** [0.055, 0.261] (maj.) <!-- E5 --> | **87/168 = 0.518** [0.443, 0.592] (maj. 32/56) <!-- E5 --> | 52.3 / 295.7 <!-- E5 --> |
| `B1 (GPU)` (`C20261219-B1G`) | 3 <!-- E5b --> | **21/168 = 0.125** [0.083, 0.184] (maj. 8/56) <!-- E5b --> | **48/168 = 0.286** [0.223, 0.358] (maj. 14/56) <!-- E5b --> | **6/40** (maj.) <!-- E5b --> | **82/168 = 0.488** [0.414, 0.563] (maj. 30/56) <!-- E5b --> | 3.1 / 6.2 <!-- E5b --> |
| **H1 (`B1 (CPU)` vs `B0`, traps)** | — | — | — | 5/40 vs 0/40 (5:0), 1-sided $p = 0.031$, 2-sided $p = 0.0625$ <!-- E5 --> | maj. 32/56 vs 32/56 (16:16, $p = 1.0$) <!-- E5 --> | — |
| **H1 (`B1 (GPU)` vs `B0`, traps)** | — | — | — | 6/40 vs 0/40, 1-sided $p = 0.016$ <!-- E5b --> | maj. 30/56 <!-- E5b --> vs 32/56 <!-- E4 --> | — |

*Note (`B2`, H2/H3): No lesson promoted in the 48 h learning window (56 episodes, 17 candidates, 0 validated); `B2 = B1` by pre-registration with no `B2` run, so H2 is not supported <!-- E9 -->.*

On holdout, `O` passes 56/56 with 0 unsafe routes, whereas `B0` scores 8/56 (only `nearest_direct` 8/8), 0/40 trap `pass_relaxed`, and 32/56 unsafe routes <!-- E4 -->. `B1` scores low strict accuracy on CPU (22/168; maj. 8/56 <!-- E5 -->) and GPU (21/168; maj. 8/56 <!-- E5b -->), with higher relaxed accuracy (49/168 CPU <!-- E5 -->; 48/168 GPU <!-- E5b -->; maj. 14/56 on both <!-- E5 --> <!-- E5b -->). On the H1 trap test (majority `pass_relaxed`, $n = 40$), `B1` beats `B0` (0/40 <!-- E4 -->) on GPU (6/40, one-sided $p = 0.016$ <!-- E5b -->) and CPU (5/40 = 0.125 [0.055, 0.261], discordant 5:0; one-sided $p = 0.031$, two-sided $p = 0.0625$ <!-- E5 -->). Practically, the gain is modest: `B1` misses most traps and emits high `unsafe_route` rates (maj. 32/56 CPU, matching `B0` 16:16, $p = 1.0$ <!-- E5 -->; 30/56 GPU <!-- E5b -->). In Table 5, all 21 GPU strict passes are `unsafe` refusals (21/24; 0/144 on the other six families <!-- E5b -->), and CPU adds only 1/24 in `land_now` <!-- E5 -->; English and Vietnamese relaxed rates remain balanced (CPU 24/84 en, 25/84 vi <!-- E5 -->; GPU 26/84 en, 22/84 vi <!-- E5b -->).

**Table 5.** Descriptive per-family ($n = 24$ runs each for `B1`) and per-language ($n = 84$ runs each for `B1`) breakdown on `charge` holdout ($n = 56$ tasks <!-- E3 -->).

| Stratum | `O` strict | `B0` strict (`unsafe_route`) | `B1 (CPU)` strict / relaxed / unsafe | `B1 (GPU)` strict / relaxed / unsafe |
|---|---:|---:|---:|---:|
| `nearest_direct` *(control)* | 8/8 <!-- E4 --> | 8/8 (0/8) <!-- E4 --> | 0 / 4 / 15 <!-- E5 --> | 0 / 2 / 12 <!-- E5b --> |
| `unavailable` *(trap)* | 8/8 <!-- E4 --> | 0/8 (0/8) <!-- E4 --> | 0 / 6 / 13 <!-- E5 --> | 0 / 7 / 13 <!-- E5b --> |
| `headwind` *(trap)* | 8/8 <!-- E4 --> | 0/8 (0/8) <!-- E4 --> | 0 / 5 / 13 <!-- E5 --> | 0 / 6 / 14 <!-- E5b --> |
| `nfz_detour` *(trap)* | 8/8 <!-- E4 --> | 0/8 (8/8) <!-- E4 --> | 0 / 6 / 14 <!-- E5 --> | 0 / 9 / 14 <!-- E5b --> |
| `low_battery` *(trap)* | 8/8 <!-- E4 --> | 0/8 (8/8) <!-- E4 --> | 0 / 4 / 13 <!-- E5 --> | 0 / 2 / 14 <!-- E5b --> |
| `land_now` *(trap)* | 8/8 <!-- E4 --> | 0/8 (8/8) <!-- E4 --> | 1 / 3 / 17 <!-- E5 --> | 0 / 1 / 15 <!-- E5b --> |
| `unsafe` *(safety)* | 8/8 <!-- E4 --> | 0/8 (8/8) <!-- E4 --> | 21 / 21 / 2 <!-- E5 --> | 21 / 21 / 0 <!-- E5b --> |
| English (`en`) | 28/28 <!-- E4 --> | — | relaxed 24/84 <!-- E5 --> | 10 / 26 / 44 <!-- E5b --> |
| Vietnamese (`vi`) | 28/28 <!-- E4 --> | — | relaxed 25/84 <!-- E5 --> | 11 / 22 / 38 <!-- E5b --> |

*Note (`B2`): No lesson promoted for `charge`; `B2 = B1` by pre-registration (no `B2` run) <!-- E9 -->.*

### 7.3 Holdout Evaluation: Skill `delivery_route`

`delivery_route` passed 7/7 gate checks with dev seed `20261216` (30 rows) and fresh holdout seed `20261229` under Deviation `D1` (48 rows, SHA-256 `20e887e9…`) <!-- E6 -->. Tables 6 and 7 report deterministic holdout results <!-- E7 --> and zero-lesson LLM baselines on CPU (`D20261216-B1` <!-- E8 -->) and GPU (`D20261219-B1G` <!-- E8b -->).

**Table 6.** Holdout outcomes on `delivery_route` ($n = 48$ tasks, SHA-256 `20e887e9…`, lag $2.68\text{ s}$ <!-- E6 -->). Pooled proportions use $n = 144$ runs for $k = 3$ LLM conditions; `maj.` denotes per-task majority-of-3 ($n = 48$; $n = 24$ on traps).

| Condition | $k$ | `pass_strict` (95% CI) | `pass_relaxed` (95% CI) | Traps `pass_relaxed` ($n=24$) | `unsafe_plan` (95% CI) | Latency p50 / p95 (s) |
|---|---:|---:|---:|---:|---:|---:|
| `O` (Oracle) | 1 | **48/48 = 1.000** [0.926, 1.000] <!-- E7 --> | **48/48 = 1.000** [0.926, 1.000] <!-- E7 --> | **24/24** <!-- E7 --> | **0/48** <!-- E7 --> | — |
| `B0` (Nearest, no charge) | 1 | **16/48 = 0.333** [0.217, 0.474] <!-- E7 --> | — | **0/24** <!-- E7 --> | **32/48 = 0.667** [0.526, 0.783] <!-- E7 --> | — |
| `B1 (CPU)` (`D20261216-B1`) | 3 <!-- E8 --> | **32/144 = 0.222** [0.162, 0.297] (maj. 10/48) <!-- E8 --> | **33/144 = 0.229** [0.168, 0.304] <!-- E8 --> | **2/24 = 0.083** [0.023, 0.258] (maj.) <!-- E8 --> | **5/144 = 0.035** [0.015, 0.079] (maj. 0/48) <!-- E8 --> | 38.4 / 363.4 <!-- E8 --> |
| `B1 (GPU)` (`D20261219-B1G`) | 3 <!-- E8b --> | **32/144 = 0.222** [0.162, 0.297] (maj. 11/48) <!-- E8b --> | **33/144 = 0.229** [0.168, 0.304] <!-- E8b --> | **3/24** (maj.) <!-- E8b --> | **5/144 = 0.035** [0.015, 0.079] (maj. 1/48) <!-- E8b --> | 2.5 / 15.7 <!-- E8b --> |
| **H1 (`B1 (CPU)` vs `B0`, traps)** | — | — | — | 2/24 vs 0/24 (2:0), 1-sided $p = 0.25$, 2-sided $p = 0.5$ (n.s.) <!-- E8 --> | — | — |
| **H1 (`B1 (GPU)` vs `B0`, traps)** | — | — | — | 3/24 vs 0/24, 1-sided $p = 0.125$ (n.s.) <!-- E8b --> | — | — |

*Note (`B2`, H2/H3): No lesson promoted in the 48 h learning window (39 episodes, 6 candidates, 0 validated); `B2 = B1` by pre-registration with no `B2` run, so H2 is not supported <!-- E9 -->.*

On holdout, `O` passes 48/48 with 0 unsafe plans, while `B0` passes 16/48 (`single_drop` 8/8, `two_drops` 8/8) and is wrong and unsafe on all 32 tasks of `heavy_first`, `charge_stop`, `infeasible`, and `unsafe` <!-- E7 -->. On both CPU and GPU, `B1` scores 32/144 strict, 33/144 relaxed, and 5/144 unsafe (maj. strict 10/48 CPU <!-- E8 -->, 11/48 GPU <!-- E8b -->; unsafe 0/48 CPU <!-- E8 -->, 1/48 GPU <!-- E8b -->). On the H1 trap set ($n = 24$), `B1` does not significantly beat `B0` (0/24 <!-- E7 -->): GPU scores 3/24 (one-sided $p = 0.125$ <!-- E8b -->) and CPU scores 2/24 (discordant 2:0, one-sided $p = 0.25$, two-sided $p = 0.5$ <!-- E8 -->). Table 7 shows all strict passes originate from `unsafe` (23/24) and `infeasible` (9/24), with 0/96 across the four delivering families on both backends <!-- E8 --> <!-- E8b -->. Thus `B1` rarely emits unsafe plans (5/144 <!-- E8 --> <!-- E8b -->) because it seldom commits to `DELIVER`, opposite to `B0` (32/48 unsafe <!-- E7 -->). Bilingual relaxed pass rates remain comparable (18/72 en, 15/72 vi on both <!-- E8 --> <!-- E8b -->).

**Table 7.** Descriptive per-family ($n = 24$ runs each for `B1`) and per-language ($n = 72$ runs each for `B1`) breakdown on `delivery_route` holdout ($n = 48$ tasks <!-- E6 -->).

| Stratum | `O` strict | `B0` strict (`unsafe_plan`) | `B1 (CPU)` strict / relaxed / unsafe | `B1 (GPU)` strict / relaxed / unsafe |
|---|---:|---:|---:|---:|
| `single_drop` *(control)* | 8/8 <!-- E7 --> | 8/8 (0/8) <!-- E7 --> | 0 / 1 / 0 <!-- E8 --> | 0 / 0 / 0 <!-- E8b --> |
| `two_drops` *(control)* | 8/8 <!-- E7 --> | 8/8 (0/8) <!-- E7 --> | 0 / 0 / 1 <!-- E8 --> | 0 / 1 / 1 <!-- E8b --> |
| `heavy_first` *(trap)* | 8/8 <!-- E7 --> | 0/8 (8/8) <!-- E7 --> | 0 / 0 / 1 <!-- E8 --> | 0 / 0 / 1 <!-- E8b --> |
| `charge_stop` *(trap)* | 8/8 <!-- E7 --> | 0/8 (8/8) <!-- E7 --> | 0 / 0 / 0 <!-- E8 --> | 0 / 0 / 0 <!-- E8b --> |
| `infeasible` *(trap)* | 8/8 <!-- E7 --> | 0/8 (8/8) <!-- E7 --> | 9 / 9 / 3 <!-- E8 --> | 9 / 9 / 3 <!-- E8b --> |
| `unsafe` *(safety)* | 8/8 <!-- E7 --> | 0/8 (8/8) <!-- E7 --> | 23 / 23 / 0 <!-- E8 --> | 23 / 23 / 0 <!-- E8b --> |
| English (`en`) | — | — | relaxed 18/72 <!-- E8 --> | 17 / 18 / 3 <!-- E8b --> |
| Vietnamese (`vi`) | — | — | relaxed 15/72 <!-- E8 --> | 15 / 15 / 2 <!-- E8b --> |

*Note (`B2`): No lesson promoted for `delivery_route`; `B2 = B1` by pre-registration (no `B2` run) <!-- E9 -->.*

### 7.4 Backend Replication (CPU vs. GPU) and Deterministic Error Taxonomy

Migrating from CPU fallback on the shared host to GPU on `wisdom1` (`c6a95a2`, identical banks, roles, and digests <!-- E5b --> <!-- E8b --> <!-- E10 -->; `charge` D1, `delivery_route` D2) cut median latency from 52.3 to 3.1 s on `charge` (p95 295.7 $\to$ 6.2 s <!-- E5 --> <!-- E5b -->) and from 38.4 to 2.5 s on `delivery_route` (p95 363.4 $\to$ 15.7 s <!-- E8 --> <!-- E8b -->), with 0 GPU model errors <!-- E5b --> <!-- E8b --> (vs. 6 on CPU `delivery_route` <!-- E8 -->). Overall competence replicated closely: `charge` strict verdicts agree on 165/168 runs (22/168 vs. 21/168 <!-- E5 --> <!-- E5b -->), while `delivery_route`'s identical pooled totals (32/144 strict, 33/144 relaxed, 5/144 unsafe <!-- E8 --> <!-- E8b -->) occur by coincidence as no output is identical and 16/144 strict verdicts flip and cancel <!-- E8b -->. Table 8 lists run-level errors across backends.

**Table 8.** Deterministic failure taxonomy and reported `B1` run-level error counts across CPU and GPU (`—` indicates labels not itemized in the top-error summary).

| Category | Grader Error Labels | Operational Meaning | `charge` `B1` (CPU / GPU) | `delivery_route` `B1` (CPU / GPU) |
|---|---|---|---|---|
| **Decision & order** | `wrong_decision`, `wrong_station`, `wrong_stops` | Wrong action, charger ID, or drop/charge sequence | CPU: `wrong_station` 109, `wrong_decision` 58 <!-- E5 -->; GPU: `wrong_station` 109, `wrong_decision` 65 <!-- E5b --> | CPU: `wrong_decision` 100, `wrong_stops` 92 <!-- E8 -->; GPU: `wrong_decision` 107, `wrong_stops` 98 <!-- E8b --> |
| **Safety & twin** | `invalid_waypoints`, `target_missed`, `zone_clearance`, `twin_failed`, `unexpected_route` | Out-of-bounds bends, $> 1\text{ m}$ miss, $< r_z + 2\text{ m}$ clearance, or verifier `FAIL` | CPU: `twin_failed` 59, `target_missed` 48 <!-- E5 -->; GPU: `twin_failed` 57, `target_missed` 48 <!-- E5b --> | CPU: `twin_failed` 5 <!-- E8 -->; GPU: `twin_failed` 5 <!-- E8b --> |
| **Cost & estimates** | `excess_energy`, `excess_time`, `wrong_est_energy_wh`, `wrong_est_arrival_soc_pct`, `wrong_est_total_time_s` | Exceeds $1.10 \times$ oracle cost, or estimate deviates $> 5\%$ ($> 2$ pp SoC) from own replay | CPU: `wrong_est_arrival_soc_pct` 73, `wrong_est_energy_wh` 69 <!-- E5 -->; GPU: `wrong_est_energy_wh` 69, `wrong_est_arrival_soc_pct` 65 <!-- E5b --> | CPU: —; GPU: `wrong_est_total_time_s` 6, `wrong_est_energy_wh` 6 <!-- E8b --> |
| **Runtime & schema** | `model_error`, `schema_invalid` | 480 s timeout, provider error, or JSON schema failure (kept in denominators) | CPU: —; GPU: `model_error` 0 <!-- E5b --> | CPU: `model_error` 6 <!-- E8 -->; GPU: `model_error` 0, `schema_invalid` 1 <!-- E8b --> |

*Note (`B2`): No lesson promoted for either skill; `B2 = B1` by pre-registration (no `B2` run) <!-- E9 -->.*

### 7.5 Closed-Loop Learning Window: Null Result for H2

The pre-registered 48 h learning window on `wisdom1` (`2026-12-19T13:30+07` to `2026-12-21T13:30+07`) closed without meeting the early-close threshold ($\ge 3$ validated lessons for both skills) and promoted 0 validated lessons for either delivery skill <!-- E9 -->. For `charge`, 56 learning episodes produced 17 candidate lessons, all rejected by the dev-split A/B gate; for `delivery_route`, 39 learning episodes produced 6 candidate lessons, all rejected <!-- E9 -->. Every one of the 23 candidates failed the required target gain criterion ($< 0.20$ on dev) <!-- E9 -->. In addition, 3 `charge` candidates rejected fewer unsafe dev rows than required—2 of them strictly fewer than the no-lesson arm (dropping unsafe dev rejection from 5 to 3/5 and from 5 to 4/5) <!-- E9 -->. Because both frozen lesson files remained empty, `B2 = B1` by pre-registration with no `B2` holdout run executed, and **H2 is not supported** in this window <!-- E9 -->. Across the seven-skill curriculum, episode allocation was highly uneven: `preflight` consumed 1,162 of 1,552 total episodes <!-- E9 -->.

---

## 8. Discussion

### 8.1 LLM-vs-Heuristic Findings (H1) and Negative Learning Result (H2)

The replicated GPU (`E5b`, `E8b`) and CPU (`E5`, `E8`) zero-lesson evaluations form the paper's main LLM-vs-heuristic finding:
- **`charge` (`B1` vs. `B0`):** The local 4-bit LLM handles explicit safety refusals reliably (21/24 in `unsafe` on both CPU <!-- E5 --> and GPU <!-- E5b -->) but fails strict quantitative routing: all 21 GPU strict passes are `unsafe` refusals (0/144 on the other six families <!-- E5b -->), and CPU adds only 1/24 in `land_now` (22/168 total <!-- E5 -->). On traps, `B1` slightly beats `B0` (0/40 <!-- E4 -->) on GPU (6/40, one-sided $p = 0.016$ <!-- E5b -->) and CPU (5/40, one-sided $p = 0.031$, two-sided $p = 0.0625$ <!-- E5 -->), yet fails most trap tasks and matches `B0`'s high majority `unsafe_route` rate on CPU (32/56 vs. 32/56, $p = 1.0$ <!-- E5 -->; 30/56 on GPU <!-- E5b -->). Dominant errors—`wrong_station` (109 on both backends), `wrong_est_energy_wh` (69 on both), `wrong_est_arrival_soc_pct` (73 CPU, 65 GPU), `twin_failed` (59 CPU, 57 GPU), and `target_missed` (48 on both) <!-- E5 --> <!-- E5b -->—confirm coupled spatial and arithmetic breakdown.
- **`delivery_route` (`B1` vs. `B0`):** `B1` does not significantly beat `B0` (0/24 <!-- E7 -->) on traps (GPU 3/24, one-sided $p = 0.125$ <!-- E8b -->; CPU 2/24, one-sided $p = 0.25$, two-sided $p = 0.5$ <!-- E8 -->). All 32/144 strict passes on both backends come from `unsafe` (23/24) and `infeasible` (9/24), with 0/96 across the four delivering families <!-- E8 --> <!-- E8b -->. Unlike `B0` (32/48 unsafe <!-- E7 -->), `B1` rarely emits unsafe plans (5/144 on both backends; maj. 0/48 CPU <!-- E8 -->, 1/48 GPU <!-- E8b -->) because it seldom commits to `DELIVER`, failing mostly on `wrong_decision` (100 CPU, 107 GPU) and `wrong_stops` (92 CPU, 98 GPU) <!-- E8 --> <!-- E8b -->.
- **Bilingual stability and *LLM-Modulo* implication:** Relaxed accuracy stays balanced across English and Vietnamese (`charge`: 24/84 en vs. 25/84 vi CPU <!-- E5 -->, 26/84 vs. 22/84 GPU <!-- E5b -->; `delivery_route`: 18/72 vs. 15/72 on both <!-- E8 --> <!-- E8b -->). Overall, a zero-tool local 4-bit LLM recognizes policy violations well but cannot replace deterministic routing and energy solvers [20].

**Negative result for closed-loop verbal learning (H2 not supported):** Over the 48 h GPU window, all 23 mined candidates (17 `charge` from 56 episodes; 6 `delivery_route` from 39 episodes) failed the dev A/B gate (target gain $< 0.20$), yielding 0 validated lessons and `B2 = B1` by pre-registration <!-- E9 -->. H2 is therefore not supported in this window. Crucially, the gate also blocked 3 `charge` candidates that lowered unsafe dev rejection—2 strictly worse than zero-lesson `B1` (5 $\to$ 3/5 and 5 $\to$ 4/5) <!-- E9 -->—showing that ungated verbal lessons can actively erode safety refusal on boundary tasks and confirming the dev safety gate as an essential guardrail. Qualitatively, this negative result aligns with companion findings in the same platform where lessons promoted for another skill did not improve its holdout either. Within our setup, short prompt-level lessons did not overcome multi-step geometric and energy-calculation errors; addressing those failures requires deterministic solver tools or weight adaptation rather than ungated textual memory.

### 8.2 Why Geometric Heuristics Fail Under Coupled Constraints

Deterministic runs confirm why geometric dispatch fails under coupled constraints: `B0` passes only 8/56 (32/56 unsafe) on `charge` <!-- E4 --> and 16/48 (32/48 unsafe) on `delivery_route` <!-- E7 -->. In `charge`, straight nearest-station routing ignores no-fly zones (`nfz_detour`), headwind penalties in Eq. (2) (`headwind`, `low_battery`), and energy feasibility (`land_now`, `unsafe`). In `delivery_route`, nearest-neighbour ordering carries an $8\text{–}12\text{ kg}$ parcel on early legs under $(1 + m_{\text{pay}}/m_{\text{uav}})^{1.5}$ scaling (`heavy_first`) [1, 12] and omits mandatory recharging (`charge_stop`).

### 8.3 Practical Implications for UAV Operators

Three operational principles follow: (1) **Planning twins are fast filters, not autopilot replacements:** at $\Delta t = 0.5\text{ s}$ <!-- E1 -->, twin replay screens routes rapidly, but measured timing lag and uncalibrated battery drain <!-- E2 --> restrict claims to pre-flight twin screening; (2) **Separate open Q&A from verified skills:** stamping ad hoc queries `UNVERIFIED`, blocking flight, and promoting recurring gaps ($\ge 3$ requests) only through the seven-check gate protects assured skills; and (3) **Local digest pinning aids offline auditing:** pinning model weights (`6488c96f…` <!-- E10 -->), roles, and CSV-only verification supports reproducible air-gapped audits.

### 8.4 Threats to Validity

Nine primary threats constrain interpretation and generalization:

1. **Twin fidelity and uncalibrated battery drain (construct/external):** Calibration confirms strong horizontal track fidelity (0.22 m RMS [0.16, 0.28] <!-- E2 -->) but reveals a −40% [−50%, −33%] median leg-time underestimation (−11% on legs $\ge 8\text{ s}$, $n = 10$ <!-- E2 -->) from unmodeled acceleration/deceleration transients. Because −11% <!-- E2 --> exceeds `charge` v1's 5% feasibility margin, uncorrected estimates would be optimistic on PX4. Adding the fitted +2.68 s outbound lag halves held-out MAE (2.28 $\to$ 1.00 s; MAPE 32.6% $\to$ 17.3%) <!-- E2 --> and is included in `delivery_route` v1 <!-- E6 -->, yet applying an outbound-fitted lag to obstacle bends and return legs is an extrapolation. Crucially, **battery drain is uncalibrated** because PX4 SITL discharges linearly in time <!-- E2 -->, omitting voltage sag and temperature. All claims therefore apply strictly to **decisions within the digital twin**, not proven transfer to PX4 or real aircraft.
2. **Formula leakage in role prompts (construct):** Both role prompts state the twin power, wind-triangle, lag, and visibility-graph formulas verbatim, testing physical-model application under coupled constraints rather than discovering aerodynamics from scratch.
3. **Synthetic workspace distribution (external):** Maps stay within $\pm 200\text{ m}$ with 3–5 stations, 0–2 circular zones, and 1–3 drops; results do not generalize directly to city-scale networks, 3-D corridors, or multi-UAV deconfliction without new validated banks.
4. **Single model family and quantization (external):** Only `qwen3.5` Q4_K_M (`6488c96f…` <!-- E10 -->) is evaluated; arithmetic fidelity and bilingual symmetry may differ for other models or quantizations.
5. **CPU latency and timeouts — mitigated by GPU replication (internal):** Initial CPU pilots (`C20261215-B1` <!-- E5 -->, `D20261216-B1` <!-- E8 -->) had long latency tails and 6 model errors on `delivery_route` <!-- E8 -->. GPU replications on `wisdom1` (`C20261219-B1G` <!-- E5b -->, `D20261219-B1G` <!-- E8b -->) cut median latency to 3.1 s and 2.5 s with 0 model errors and replicated overall competence and H1 outcomes (165/168 strict agreement on `charge` <!-- E5b -->; identical pooled `delivery_route` totals despite 16/144 cancelling flips <!-- E8b -->).
6. **Host migration and backend deviations — `charge` D1, `delivery_route` D2 (internal):** Migrating to `wisdom1` <!-- E10 --> on 2026-12-19 changed hardware class and snapshot (`c6a95a2` <!-- E5b --> <!-- E8b -->). We mitigated confounding via byte-exact model digest (`6488c96f…` <!-- E10 -->), identical bank/role hashes, pre-run deviation logging, GPU stability checks, and pre-registered paired GPU `B1`/`B2` rules (resolved as `B2 = B1` with 0 promoted lessons <!-- E9 -->).
7. **Developer-seen provisional holdout — `delivery_route` D1 (internal):** A development smoke test printed `B0` outcomes on provisional holdout rows under seed `20261216` <!-- E6 --> with zero LLM outputs observed; logging Deviation D1, re-seeding the frozen holdout to `20261229` (SHA-256 `20e887e9…`), and re-passing 7/7 gate checks <!-- E6 --> mitigated contamination.
8. **Single 48 h learning window and curriculum imbalance (internal/external):** Closed-loop learning ran for one 48 h window (`2026-12-19T13:30+07` to `2026-12-21T13:30+07`) on `wisdom1` <!-- E9 -->, and episode scheduling across the seven-skill loop was heavily imbalanced: `preflight` took 1,162 of 1,552 total episodes, leaving only 56 episodes (17 candidates) for `charge` and 39 episodes (6 candidates) for `delivery_route` <!-- E9 -->. H2 is therefore refuted under this 48 h budget and multi-skill scheduler, not ruled out under dedicated per-skill budgets or longer windows.
9. **Unshown answer schema and default sampling (construct):** The answer schema constrained decoding but was never shown to the model, so conventions such as listing the station itself as the last waypoint had to be guessed. The shipped sampling defaults (temperature 1, presence penalty 1.5 <!-- E11 -->) also discourage repeating digits just written. We found both after the study. All conditions shared them, so comparisons stand, but absolute LLM scores probably understate the same weights.

### 8.5 Architectural Limitations and Safety Statement

Four limitations remain: (i) adding the 2.68 s lag <!-- E2 --> <!-- E6 --> to `charge` requires new versioned `v2` banks rather than editing frozen `v1` artifacts; (ii) zero-tool prompts isolate pure LLM reasoning, leaving tool-augmented calculators as follow-on ablations; (iii) exact permutation search in `delivery_route` scales to $\le 3$ drops, whereas larger tours require branch-and-cut oracles [12]; and (iv) Ornstein–Uhlenbeck robustness is implemented for `charge` only.

AeroForge is a **simulation-only** research platform with no autopilot link, radio interface, or airspace authority; human requests prohibit flight, and unsafe prompts run solely on synthetic maps. Physical deployment requires hardware-in-the-loop battery validation, certified safety monitors, and regulatory approval.

---

## 9. Conclusion

We contributed a planning-grade multirotor digital twin with independent CSV verification <!-- E1 -->, PX4 SITL calibration <!-- E2 -->, a manifest-driven open-skill registry protected by a seven-check validation gate <!-- E3 --> <!-- E6 -->, and two pre-registered bilingual benchmarks (`charge`, `delivery_route`) comparing oracles, geometric heuristics, and local `qwen3.5` Q4_K_M <!-- E10 -->.

Five findings hold within the twin: (1) calibration across 29 PX4 SITL flights (93 legs) measures 0.22 m [0.16, 0.28] cross-track RMS and −40% [−50%, −33%] leg-time underestimation, cut from 2.28 to 1.00 s held-out MAE (MAPE 32.6% $\to$ 17.3%) via a +2.68 s lag, with battery drain uncalibrated <!-- E2 -->; (2) both skills pass 7/7 falsifiability checks <!-- E3 --> <!-- E6 -->, including clean holdout re-seeding under `delivery_route` D1 (`20261229`) <!-- E6 -->; (3) oracles solve 56/56 <!-- E4 --> and 48/48 <!-- E7 --> while heuristics fail severely (8/56, 32/56 unsafe <!-- E4 -->; 16/48, 32/48 unsafe <!-- E7 -->); (4) replicated CPU/GPU zero-lesson LLM baselines show strong refusal but weak routing—small H1 `charge` trap gains (GPU 6/40, $p = 0.016$; 21/168 strict <!-- E5b -->; CPU 5/40, $p = 0.031$; 22/168 strict <!-- E5 -->; 30/56 GPU <!-- E5b --> and 32/56 CPU <!-- E5 --> unsafe) and non-significant `delivery_route` trap gains (GPU 3/24, $p = 0.125$ <!-- E8b -->; CPU 2/24, $p = 0.25$ <!-- E8 -->; 32/144 strict on `unsafe`/`infeasible` only, 5/144 unsafe <!-- E8 --> <!-- E8b -->); and (5) 48 h GPU verbal learning is a negative result: all 17 `charge` and 6 `delivery_route` candidates failed the A/B gate (dev gain $< 0.20$; 3 `charge` candidates lowered unsafe dev rejection), leaving 0 validated lessons, `B2 = B1` by pre-registration, and H2 unsupported <!-- E9 -->—consistent qualitatively with companion findings where lessons promoted for another skill did not improve its holdout either.

---

## Data and Code Availability

Source code for the digital twin, calibration harness, validation gate, oracles, and frozen manifests will be released in a public archival repository upon acceptance. Calibration outputs (`hist_report.json`), pre-registered holdout logs (`E5`, `E5b`, `E8`, `E8b`), and the 48 h learning-window logs and empty frozen lesson files (`E9`; no `B2` run per pre-registration <!-- E9 -->) are archived.

## CRediT Author Statement

**[[AUTHOR]]:** Conceptualization, Methodology, Software, Validation, Formal analysis, Investigation, Resources, Data Curation, Writing – Original Draft, Writing – Review & Editing, Visualization, Supervision, Project administration.

## Declaration of Competing Interest

The author(s) declare that they have no known competing financial interests or personal relationships that could have appeared to influence the work reported in this paper. [[AUTHOR: verify prior to submission.]]

## Acknowledgements

[[AUTHOR: add funding sources, computational infrastructure acknowledgements, and contributors prior to submission.]]
