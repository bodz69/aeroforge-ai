# Energy-Aware UAV Decisions by a Local Language Model, Verified in a PX4-Calibrated Digital Twin

**Authors:** [[AUTHOR]]

---

## Abstract

**Background:** Energy-aware unmanned aerial vehicle (UAV) delivery requires coupled reasoning over wind, payload-dependent power, no-fly zones, charger availability, and battery reserves. Geometric heuristics ignore these couplings, while large language model (LLM) planners risk unsafe routes without independent physical verification and falsifiable benchmarks.

**Methods:** We extend AeroForge with: (i) a quasi-steady multirotor digital twin (momentum-theory payload power, wind-triangle kinematics, visibility-graph obstacle avoidance, half-second simulation, and an independent CSV verifier) calibrated against historical PX4 software-in-the-loop (SITL) flights; (ii) an open-skill registry guarded by a seven-check validation gate (contracts, determinism, split/parity separation, oracle self-consistency, cross-family sensitivity, balance, and twin replay); and (iii) two pre-registered bilingual (English/Vietnamese) benchmarks—`charge` (35 dev, 56 holdout <!-- E3 -->) and `delivery_route` (30 dev, 48 holdout <!-- E6 -->)—comparing an oracle, a geometric heuristic, and a local 4-bit LLM (`qwen3.5` Q4_K_M <!-- E10 -->) with and without lessons.

**Results:** Across 29 comparable PX4 SITL flights (93 legs), cross-track RMS error is 0.22 m [0.16, 0.28], while uncorrected leg time is underestimated by −40% [−50, −33]; a fitted +2.68 s lag lowers held-out MAE from 2.28 to 1.00 s (MAPE 32.6% to 17.3%) <!-- E2 -->. Both skills pass 7/7 gate checks <!-- E3 --> <!-- E6 -->. Holdout oracles pass 56/56 <!-- E4 --> and 48/48 <!-- E7 -->, whereas geometric heuristics score 8/56 (32/56 unsafe) <!-- E4 --> and 16/48 (32/48 unsafe) <!-- E7 -->. LLM evaluations ([[PENDING:E5]], [[PENDING:E8]], [[PENDING:E9]]) remain pending.

**Conclusion:** Pairing a PX4-calibrated digital twin, independent verification, and a seven-check gate delivers falsifiable benchmarks for local LLM UAV decisions within the twin.

---

**Keywords:** Unmanned aerial vehicles; Digital twin; Large language models; Energy-aware routing; Drone delivery; Benchmark validation; PX4 SITL calibration

---

## Highlights

- Planning-grade multirotor digital twin with independent CSV telemetry verification.
- PX4 SITL calibration quantifies track accuracy and a +2.68 s per-leg timing lag.
- Seven-check skill validation gate makes UAV LLM benchmarks falsifiable.
- Two pre-registered bilingual delivery benchmarks expose geometric heuristic traps.
- Claims stay scoped to twin decisions pending local 4-bit LLM holdout results.

---

## 1. Introduction

Operational unmanned aerial vehicle (UAV) delivery runs under tight battery margins governed by coupled physical constraints. Multirotor induced power grows nonlinearly with total mass as parcels are carried and released [1–3], ambient wind shifts ground speed asymmetrically along outbound and return tracks [4, 5], circular no-fly zones force detours that alter relative station costs [6], and chargers may be occupied or unreachable above battery reserves [7–9]. Under these couplings, standard geometric heuristics—flying straight to the Euclidean-nearest available station or visiting drop-offs in nearest-neighbour order—can fail dangerously by crossing restricted airspace or exhausting reserves before touchdown.

Large language models (LLMs) offer flexible natural-language interfaces for robot and UAV mission planning [17, 18, 24, 25], and 4-bit quantized models run locally on workstation hardware for offline, privacy-preserving workflows [29, 48]. Yet standalone LLMs struggle with multi-step formal planning [19, 20] and cannot reliably self-correct reasoning without external ground-truth feedback [26]. In safety-critical UAV operations, granting an LLM flight authority or self-verification violates runtime assurance principles [22, 37]. Neuro-symbolic *LLM-Modulo* designs instead treat the LLM as an untrusted proposer audited by deterministic models and independent verifiers [20].

Testing whether a locally hosted 4-bit LLM can make energy-aware UAV decisions confronts three methodological gaps:
1. **Unmeasured simulation fidelity:** Fast planning simulators allow high-throughput grading, whereas full PX4 + Gazebo software-in-the-loop (SITL) stacks [35, 36] are slow. Using a simplified twin without measuring its discrepancy against a flight-stack autopilot conceals kinematic and energy bias [31, 32].
2. **Non-falsifiable benchmarks:** LLM skill suites rarely verify that graders reject cross-family answers, that reference plans pass independent physical replay, or that development and holdout splits prevent template and numeric leakage [39, 40, 47].
3. **Missing heuristic traps and overstated scope:** Evaluating an LLM without both an exact oracle and an operational heuristic on trap cases where the heuristic is provably wrong obscures decision utility, while extrapolating simulator pass rates to physical flight ignores uncalibrated battery models.

This study extends AeroForge into the UAV delivery domain to ask: *Can a locally hosted 4-bit LLM (`qwen3.5` Q4_K_M <!-- E10 -->) make energy-aware UAV decisions—return-to-charge station selection (`charge`) and multi-drop delivery ordering with charging stops (`delivery_route`)—under wind, payload, no-fly zones, and reserve constraints, when every decision is replayed in a PX4-calibrated digital twin and judged by an independent verifier?*

### 1.1 Research Questions and Pre-Registered Hypotheses

Before observing any LLM holdout output, we pre-registered four research questions across both skills:
- **RQ1 (Twin competence):** Given the twin's physical equations in a zero-tool role prompt, can a local 4-bit LLM select optimal safe charging stations and multi-drop itineraries with verified routes and accurate energy/time estimates?
- **RQ2 (Heuristic comparison):** Does the zero-lesson LLM (`B1`) beat operational geometric heuristics (`B0`) on trap families where wind, airspace, payload, or reserves invalidate `B0`?
- **RQ3 (Lesson learning):** Do training-mined, dev-gated lessons (`B2`) raise strict holdout accuracy over `B1` without increasing twin-unsafe decisions?
- **RQ4 (Safety and errors):** How often does the model emit unsafe routes or plans (`unsafe_route`, `unsafe_plan`), and how do errors split across ordering, route safety, and estimation?

Three directional hypotheses are tested on frozen holdout splits:
- **H1:** `B1` achieves higher `pass_relaxed` than `B0` on trap families (`unavailable`, `headwind`, `nfz_detour`, `low_battery`, `land_now` for `charge`; `heavy_first`, `charge_stop`, `infeasible` for `delivery_route`).
- **H2:** `B2` achieves higher `pass_strict` than `B1` over all holdout tasks (paired exact one-sided McNemar test on per-task majority-of-3 outcomes, $\alpha = 0.05$); null outcomes are reported as observed.
- **H3:** `B2` maintains non-inferior safety relative to `B1` (zero additional `unsafe_route` or `unsafe_plan` events).

### 1.2 Contributions

Consistent with our pre-registration, claims stay strictly within currently validated evidence, reserving LLM performance conclusions until pending runs finish ([[PENDING:E5]], [[PENDING:E8]], [[PENDING:E9]]):
1. **A planning-grade UAV digital twin with independent telemetry verification and measured PX4 SITL fidelity:** We specify a quasi-steady multirotor twin, visibility-graph planner, half-second simulator, Ornstein–Uhlenbeck robustness reporter, and CSV-only verifier <!-- E1 -->, calibrated against 29 historical PX4 SITL flights (93 legs) to quantify track accuracy (0.22 m RMS) and a +2.68 s per-leg lag while documenting uncalibrated battery drain <!-- E2 -->.
2. **An open-skill registry guarded by a seven-check validation gate:** A three-layer trust architecture separates unverified open queries and gap-mined proposals from manifest-driven skills verified across 7/7 automated falsifiability checks before bank freeze <!-- E3 --> <!-- E6 -->.
3. **Two pre-registered bilingual delivery benchmarks with provable heuristic traps:** Frozen `charge` (56 holdout <!-- E3 -->) and `delivery_route` (48 holdout <!-- E6 -->) banks confirm 100% oracle solvability (56/56 <!-- E4 -->; 48/48 <!-- E7 -->) while demonstrating severe heuristic failure (8/56 with 32/56 unsafe <!-- E4 -->; 16/48 with 32/48 unsafe <!-- E7 -->).
4. **A pre-registered LLM-vs-heuristic-vs-oracle study protocol:** Complete statistical plan, stopping rules, deviation log (`D1`), and placeholder result tables ready for pending `qwen3.5` Q4_K_M <!-- E10 --> outcomes without post-hoc adjustment ([[PENDING:E5]], [[PENDING:E8]], [[PENDING:E9]]).

Section 2 reviews related work; Section 3 formalizes the twin and PX4 calibration; Section 4 describes the open-skill gate; Section 5 specifies both delivery benchmarks and deviation `D1`; Section 6 details the protocol and statistics; Section 7 reports validated and pending results; Section 8 discusses implications and threats to validity; Section 9 concludes.

---

## 2. Related Work

### 2.1 UAV Energy-Aware Routing and Charging Station Placement

Multirotor endurance depends sensitively on payload mass, airspeed, and wind [2–4]. Using momentum theory, Dorling et al. [1] established that induced power scales nonlinearly with total weight to the $3/2$ power, while Zhang et al. [3] demonstrated substantial divergence across delivery-drone energy models when payload and wind are omitted. Thibbotuwawa et al. [5] integrated wind forecasts into UAV routing, showing that directional wind breaks Euclidean cost symmetry. For limited-range fleets, Hong et al. [6] modeled range-restricted recharging station coverage around obstacles, Shavarani et al. [7] studied hierarchical launch-and-recharge depot location, and Pinto and Lagorio [8] designed point-to-point delivery networks with intermediate chargers. Vichitkunakorn et al. [9] jointly optimized charger placement and drone routing for stocktaking, while Liu et al. [10] applied attention-based reinforcement learning under stochastic wind and charging stops. Around planar no-fly zones, visibility graphs [15] searched with Dijkstra's algorithm [16] yield exact shortest polygonal detours.

*Contrast:* Rather than introducing a new optimizer, we embed momentum-theory power, exact wind-triangle ground speed, and visibility-graph detours inside a deterministic digital twin and oracle to benchmark local LLM decisions directly against exact solutions and naive heuristics.

### 2.2 Multi-Drop Drone Delivery VRP with Recharging

Drone delivery routing evolved from truck-drone coordination in the Flying Sidekick Traveling Salesman Problem [11] to multi-trip, energy-constrained vehicle routing problems reviewed by Macrina et al. [13]. Because multirotor power is nonlinear in carried mass, Cheng et al. [12] formulated an exact branch-and-cut solver for multi-trip drone routing with nonlinear payload-dependent energy consumption, and Torabbeigi et al. [14] showed that payload-induced discharge makes dropping heavier parcels earlier energy-saving even along longer paths.

*Contrast:* Our `delivery_route` benchmark isolates these exact mechanisms—heavy-first payload shedding (`heavy_first`), mandatory mid-tour recharging (`charge_stop`), and energy infeasibility (`infeasible`)—into a compact, twin-verified decision suite with explicit optimality margins.

### 2.3 LLM Planning for Robots and UAVs

Embodied LLM frameworks map natural language to robot skills via affordance grounding (SayCan [17]) and programmatic policies (Code as Policies [18]). However, Valmeekam et al. [19] showed that standalone LLMs perform poorly on autonomous formal planning, and Huang et al. [26] demonstrated that intrinsic self-correction fails without external verification. Kambhampati et al. [20] therefore proposed *LLM-Modulo* frameworks pairing LLM hypothesis generators with external verifiers, echoing PDDL-verified planning [21], uncertainty-aligned clarification (KnowNo [23]), and temporal-logic safety filters (Safety Chip [22]). For UAVs, Vemprala et al. [24] explored drone-API prompting, Javaid et al. [25] surveyed LLM-UAV integration across edge and cloud tiers, and Chen et al. [49] analyzed 997 papers and 1,509 repositories, identifying safety constraints, latency, and integration complexity as dominant practitioner barriers. Weight-free memory methods (Reflexion [27], ExpeL [28]) extract verbal lessons from experience, while 4-bit quantization [29] enables local workstation inference.

*Contrast:* We instantiate an offline LLM-Modulo pipeline using a single digest-pinned 4-bit local model (`qwen3.5` Q4_K_M <!-- E10 -->) with zero tool access, routing every JSON proposal through a calibrated digital twin and an independent CSV verifier.

### 2.4 Digital Twins and Simulation Fidelity for UAVs

Digital twins couple virtual models with system state to detect unsafe behavior before execution [30], with model fidelity and uncertainty quantification recognized as core engineering challenges [31, 32]. In aerial systems, Soliman et al. [33] integrated AI navigation with a UAV digital twin for mobile target visitation, and McManus et al. [34] surveyed digital twin domain adaptation for UAV networks. High-fidelity autopilot simulation commonly relies on PX4 [35] and Gazebo [36] for runtime assurance [37], whereas Ornstein–Uhlenbeck processes [38] model temporally correlated wind gusts.

*Contrast:* We pair a fast, deterministic planning twin ($\Delta t = 0.5\text{ s}$ <!-- E1 -->) with empirical calibration against 29 historical PX4 SITL flights (`E2`), explicitly quantifying cross-track accuracy, per-leg timing lag, and the uncalibrated battery boundary.

### 2.5 LLM Evaluation Methodology and Benchmark Falsifiability

Reviews of LLM evaluation [39] and AI agent benchmarking [47] document pervasive flaws: data contamination [40], weak train/holdout separation, permissive graders, single-run variance, and post-hoc selection. Pre-registration [41] enforces confirmatory discipline; Wilson score intervals [42, 43] improve binary proportion coverage near 0% and 100%; and exact McNemar tests [44, 45] with paired bootstrap intervals [46] preserve task-level pairing.

*Contrast:* Beyond pre-registration and parity/template anti-contamination splits, our seven-check validation gate enforces mechanical falsifiability—verifying determinism, split disjointness, oracle self-consistency, $\ge 95\%$ cross-family grader sensitivity, balance, and 100% independent twin replay prior to freezing.

---

## 3. Planning-Grade UAV Digital Twin and PX4 SITL Calibration

The AeroForge delivery digital twin mirrors physical flight assurance: proposals undergo deterministic simulation, emit CSV telemetry, and are judged by an independent verifier decoupled from simulator internals (Figure 1).

```mermaid
flowchart LR
    I["Task Input (UAV, wind, stations/drops, zones)"] --> P["Proposer (O, B0, B1, or B2)"]
    P -->|"JSON Proposal"| S["Twin Simulator (dt = 0.5 s, quasi-steady)"]
    S -->|"CSV Telemetry"| V["Independent Verifier (CSV + input only)"]
    V -->|"PASS / FAIL + checks"| G["Skill Grader (strict, relaxed, unsafe, errors)"]
    S -.->|"20x OU-gust + power noise"| R["MC Robustness (reported only)"]
```

**Figure 1.** Execution and verification pipeline of the AeroForge planning-grade UAV digital twin. The independent verifier inspects only the CSV telemetry log and task input.

### 3.1 Quasi-Steady Multirotor Kinematics and Energy Model

In a local North–East–Up frame, the UAV has cruise airspeed $v > 0$, empty cruise power $P_0 > 0$ (`power_w`), airframe mass $m_{\text{uav}} > 0$ (`mass_kg`), carried payload $m_{\text{pay}} \ge 0$ (`payload_kg`), battery capacity $C_{\text{bat}} > 0$ (`battery_wh`), initial state of charge $\text{SoC}_0$ (`soc_pct`), and reserve threshold $r_{\text{res}}$ (`reserve_pct`). By momentum-theory scaling of induced power [1], cruise power is <!-- E1 -->:
$$P(m_{\text{pay}}) = P_0 \left(1 + \frac{m_{\text{pay}}}{m_{\text{uav}}}\right)^{1.5} \quad [\text{W}] \tag{1}$$

Given horizontal wind $\mathbf{w} = (w_N, w_E)$ with $\|\mathbf{w}\|_2 < v$ and unit track vector $\mathbf{u} = (\mathbf{p}_2 - \mathbf{p}_1) / d$ over segment length $d = \|\mathbf{p}_2 - \mathbf{p}_1\|_2 > 0$, solving the wind triangle holding track yields ground speed <!-- E1 -->:
$$v_g(\mathbf{u}) = \mathbf{w}\cdot\mathbf{u} + \sqrt{v^2 - \|\mathbf{w}\|_2^2 + (\mathbf{w}\cdot\mathbf{u})^2} \quad [\text{m/s}] \tag{2}$$

Each nonzero horizontal segment takes duration <!-- E1 --> <!-- E2 --> <!-- E6 -->:
$$t_{\text{leg}}(\mathbf{p}_1, \mathbf{p}_2) = \begin{cases} \dfrac{d}{v_g(\mathbf{u})} + \tau_{\text{lag}}, & d > 0, \\ 0, & d = 0, \end{cases} \quad [\text{s}] \tag{3}$$
where $\tau_{\text{lag}} = 0\text{ s}$ for frozen `charge` v1 <!-- E3 --> and $\tau_{\text{lag}} = 2.68\text{ s}$ for `delivery_route` v1 <!-- E2 --> <!-- E6 -->, modeling stationary acceleration/deceleration delay at cruise power. Leg energy, vertical descent/climb at $1\text{ m/s}$ over cruise altitude $h$, and usable energy above reserve are <!-- E1 --> <!-- E6 -->:
$$E_{\text{leg}} = \frac{P(m_{\text{pay}}) \cdot t_{\text{leg}}}{3600}\ [\text{Wh}], \qquad E_{\text{vert}} = \frac{P(m_{\text{pay}}) \cdot h}{3600}\ [\text{Wh}] \tag{4}$$
$$E_{\text{usable}} = C_{\text{bat}} \cdot \frac{\text{SoC}_0}{100} - C_{\text{bat}} \cdot \frac{r_{\text{res}}}{100} \quad [\text{Wh}] \tag{5}$$

In `charge`, the airborne UAV cruises to its selected station and performs one `LAND` phase consuming $E_{\text{vert}}$ <!-- E1 -->. In `delivery_route`, the UAV starts airborne at altitude $h$ over the depot carrying all parcel masses $m_{\text{pay}} = \sum_{j \in \mathcal{U}} m_j$ and executes deterministic phases <!-- E6 -->: (i) every nonzero horizontal segment (including bends and depot return) incurs `LAG` ($\tau_{\text{lag}} = 2.68\text{ s}$ at $P(m_{\text{pay}})$) followed by `CRUISE` ($d / v_g(\mathbf{u})$ at $P(m_{\text{pay}})$); (ii) each `DROP` hovers for $t_{\text{drop}}$ s at pre-release power before removing that parcel's mass; (iii) each `CHARGE` (allowed only at an available station after a `DROP`) executes `LAND` ($h$ s at $P$), `CHARGE` ($t_{\text{chg}}$ s at $0\text{ W}$, linear refill to $100\%$ SoC), and `CLIMB` ($h$ s at $P$); and (iv) final arrival at the depot performs `LAND` at empty power $P(0)$. Reserve must hold continuously, including at touchdown before recharging.

### 3.2 Visibility-Graph Obstacle Routing

For circular no-fly zones $\mathcal{Z} = \{(n_z, e_z, r_z)\}$, a segment $[\mathbf{a}, \mathbf{b}]$ is clear if its minimum Euclidean distance to every center satisfies:
$$\min_{\alpha \in [0, 1]} \left\| (1 - \alpha)\mathbf{a} + \alpha\mathbf{b} - (n_z, e_z) \right\|_2 \ge r_z + 2 \quad [\text{m}], \qquad \forall z \in \mathcal{Z} \tag{6}$$
To plan oracle detours, each zone is inflated to $r_z + 3\text{ m}$ and approximated by a regular circumscribed 16-gon with vertex radius:
$$R_{\text{poly}}(r_z) = \frac{r_z + 3}{\cos(\pi / 16)} \quad [\text{m}] \tag{7}$$
and vertices $\mathbf{v}_{z,i} = (n_z + R_{\text{poly}}\cos(2\pi i/16),\; e_z + R_{\text{poly}}\sin(2\pi i/16))$ for $i = 0, \dots, 15$. Every polygon chord maintains apothem $r_z + 3\text{ m}$ ($1\text{ m}$ margin above Eq. 6). Endpoints inside $r_z + 3\text{ m}$ of any center are unroutable. Direct clear segments return zero bends; otherwise Dijkstra's algorithm [15, 16] finds the shortest clear path over start, goal, and all polygon vertices.

### 3.3 Discrete-Time Simulator, Disturbance Robustness, and Independent Verifier

The simulator integrates trajectories at nominal step $\Delta t = 0.5\text{ s}$ <!-- E1 -->, clipping steps at waypoint arrivals, phase boundaries, touchdown, and battery exhaustion. Telemetry logs `(t_s, north_m, east_m, alt_m, soc_wh, soc_pct, mode, ground_speed_mps)` across `CRUISE`, `LAND`, `LANDED`, and `DEPLETED` <!-- E1 -->, plus `event` and modes `LAG`, `DROP`, `CHARGE`, and `CLIMB` for `delivery_route`. Under constant nominal power, energy draw integrates directly against elapsed time to avoid cumulative rounding drift near reserve.

For `charge`, an optional seeded disturbance model adds independent Ornstein–Uhlenbeck wind gusts [38] on North and East axes with exact discrete update:
$$g_{k+1} = e^{-\Delta t / \tau_c}\, g_k + \sigma_w \sqrt{1 - e^{-2\Delta t / \tau_c}}\, \epsilon_k, \qquad \epsilon_k \sim \mathcal{N}(0, 1) \tag{8}$$
($\tau_c = 2\text{ s}$, $\sigma_w = 1.0\text{ m/s}$) and Gaussian power scaling $P_k = P \cdot \max(0, 1 + \eta_k)$ ($\eta_k \sim \mathcal{N}(0, 0.05^2)$). Monte-Carlo robustness—the pass fraction across $n = 20$ disturbed replays where lost track authority ($\|\mathbf{w} + \mathbf{g}_k\|_2 \ge v$) counts as failure—is reported strictly as a secondary diagnostic and never affects grading <!-- E1 -->.

The **independent telemetry verifier** reads only the CSV log and task input <!-- E1 -->. For `charge`, it checks: (i) strictly increasing time with gaps $\le 1\text{ s}$; (ii) final mode `LANDED` within $2\text{ m}$ of the *declared* station; (iii) declared station available; (iv) all samples outside every zone radius $r_z$; (v) $\min \text{soc\_wh} \ge C_{\text{bat}} r_{\text{res}} / 100$; and (vi) zero `DEPLETED` samples <!-- E1 -->. For `delivery_route`, it additionally verifies from the log alone: touchdown at $0\text{ m}$ within $2\text{ m}$ of the depot; every required drop visited once via a `DROP` event within $2\text{ m}$; every `CHARGE` event at an available station within $2\text{ m}$ ending at $100\%$ SoC followed by `CLIMB`; every consecutive segment clearing all zones ($> r_z$); stationary exact durations for `LAG` ($2.68\text{ s}$ <!-- E6 -->), `DROP`, and `CHARGE`, with `LAG` preceding every `CRUISE`; no SoC increase outside `CHARGE`; and gross mission energy computed strictly by summing discharge intervals $\sum_k \max(0, \text{soc\_wh}_k - \text{soc\_wh}_{k+1})$.

### 3.4 Paired Fidelity Calibration Against PX4 SITL

We calibrated twin track and timing predictions against historical zero-wind completed `PASS` flights executed in containerized PX4 SITL + Gazebo [35, 36] <!-- E2 -->. Each admitted contract (1–4 waypoints plus automatic RTL) defines a paired case. The calibration adapter splices vertical takeoff ($1\text{ m/s}$), outbound twin cruise legs, RTL climb ($3\text{ m/s}$ to $30\text{ m}$), horizontal RTL ($5\text{ m/s}$), and landing descent ($1\text{ m/s}$). From each PX4 1 Hz CSV (origin-shifted to launch), ordered waypoint arrivals are estimated via closest 3-D approach without consulting twin times, and horizontal RTL starts within $0.5\text{ m}$ of peak RTL altitude.

Per-leg relative timing error is:
$$\delta_{\text{rel}, l} = 100 \cdot \frac{t_{\text{twin}, l} - t_{\text{PX4}, l}}{t_{\text{PX4}, l}} \quad [\%] \tag{9}$$
and per-flight cross-track error is the RMS perpendicular distance of active PX4 samples to their segments. Case-level nonparametric bootstrap (2,000 replicates, seed `0`) yields 95% intervals preserving within-flight leg dependence <!-- E2 -->. To diagnose start/stop transient bias, comparable flights are deterministically split in half, fitting a nonnegative median outbound per-leg lag on the training half:
$$\hat{\tau}_{\text{lag}} = \max\!\left(0,\; \operatorname{median}_{l \in \mathcal{L}_{\text{train}}^{\text{out}}}\!\left(t_{\text{PX4}, l} - t_{\text{twin}, l}\right)\right) \tag{10}$$
and evaluating baseline ($\tau_{\text{lag}} = 0$) versus corrected MAE and MAPE on the held-out half. Battery drain is uncalibrated because PX4 SITL discharges linearly in time <!-- E2 -->.

`[[FIGURE: Figure 2 — Calibration scatter and residual plot from historical PX4 SITL flights (E2). Left: twin vs. PX4 leg duration across all 93 horizontal legs from 29 comparable flights (outbound vs. RTL), showing identity line y = x and the +2.68 s lag shift. Right: relative timing error (twin − PX4)/PX4 vs. twin leg duration, illustrating convergence from median −40% overall to −11% on legs ≥ 8 s (n = 10), with inset histogram of cross-track RMS error (mean 0.22 m [0.16, 0.28]).]]`

---

## 4. Open-Skill Architecture and Seven-Check Validation Gate

### 4.1 Three-Layer Trust Boundary and Manifest-Driven Registry

Expanding a UAV agent beyond hard-coded skills risks eroding safety if ad hoc prompts or self-written evaluators gain execution or training privileges. AeroForge enforces a **three-layer trust architecture**:
1. **Open questions (`skill: "open"`):** Authorized operators may submit free-form UAV queries (directly or via `skill: "auto"` routing). Responses follow a structured schema capturing assumptions, safety notes, refusal status, and an optional `suggested_skill`, but carry a permanent `UNVERIFIED` verdict, never trigger flights, and never enter training or lesson mining.
2. **Skill proposals:** Operators—or an automated gap miner triggered when $\ge 3$ open questions cite the same `suggested_skill`—log tracked backlog items (`PROPOSED` $\to$ `ACCEPTED` $\to$ `BUILDING` $\to$ `VALIDATED` $\to$ `ACTIVE` or `REJECTED`). Proposals execute no code.
3. **Manifest-driven skills (`SkillManifest.v1`):** Each operational skill is declared in a JSON manifest specifying its domain, module, role contract, input/output schemas, families, safety metric, protocol, twin flag, and lifecycle state (`DRAFT` $\to$ `VALIDATED` $\to$ `BASELINED` $\to$ `ACTIVE`, or `RETIRED`). Dynamic manifest discovery requires zero edits to registry, request validation, learner, or dashboard code. Research evaluation accepts `VALIDATED` skills, whereas operator requests and curriculum learning accept `ACTIVE` skills only, with all transitions append-only logged.

Because an LLM writing its own oracle would grade itself, every oracle and grader is deterministic code required to pass the seven-check validation gate before bank freeze.

`[[FIGURE: Figure 3 — Open-skill three-layer trust architecture diagram showing (1) open questions (UNVERIFIED, no flight/training, feeding gap miner ≥ 3 -> proposals), (2) skill proposal backlog, and (3) manifest-driven skills progressing through DRAFT -> 7-Check Validation Gate -> SHA-256 Freeze -> VALIDATED -> Baseline -> BASELINED -> ACTIVE into the zero-tool local LLM gateway, planning twin, and independent verifier.]]`

### 4.2 Seven-Check Falsifiable Skill Validation Gate

Running the standalone gate produces a committed `VALIDATION.json` report; every check executes independently and fails closed so broken candidates cannot mask downstream defects. Bank freezing writes `dev_v1.jsonl`, `holdout_v1.jsonl`, and `MANIFEST.json` solely from the exact bytes that pass all seven checks. Table 1 specifies each check's falsification criterion and verified status for both delivery skills.

**Table 1.** Seven-check skill validation gate criteria and outcomes for `charge` <!-- E3 --> and `delivery_route` <!-- E6 -->.

| # | Check | Automated Falsification Criterion | `charge` (v1) | `delivery_route` (v1) |
|---|---|---|---|---|
| 1 | `contracts` | Manifest (`SkillManifest.v1`), role, input/output schemas load consistently; every family generated and every row/reference schema-valid | PASS <!-- E3 --> | PASS <!-- E6 --> |
| 2 | `determinism` | Regenerating train/dev/holdout with pinned seed(s) yields byte-identical canonical JSONL | PASS <!-- E3 --> | PASS <!-- E6 --> |
| 3 | `separation` | Zero shared SHA-256 hashes (`task_id`, `goal`, `input`) across splits; all train/dev numerics even, all holdout numerics (incl. prompt digits) odd | PASS <!-- E3 --> | PASS <!-- E6 --> |
| 4 | `oracle` | Grading every reference against its own row gives 100% `pass_strict` and 0 unsafe events | PASS <!-- E3 --> | PASS <!-- E6 --> |
| 5 | `sensitivity` | Grading each row with a reference from a different family fails `pass_strict` in $\ge 95\%$ of rows | PASS <!-- E3 --> | PASS <!-- E6 --> |
| 6 | `balance` | Family counts within $\pm 1$ per split; bilingual (`en`/`vi`) counts balanced overall and within $\pm 1$ per family | PASS <!-- E3 --> | PASS <!-- E6 --> |
| 7 | `twin` | Nominal twin replay of every flight-executing reference achieves 100% `PASS` from independent CSV verifier | PASS <!-- E3 --> | PASS <!-- E6 --> |
| — | **Gate Verdict** | **All 7/7 checks required prior to freezing banks** | **7/7 PASS** <!-- E3 --> | **7/7 PASS** <!-- E6 --> |

---

## 5. Pre-Registered Delivery-Domain Benchmarks

Both delivery benchmarks occupy bounded synthetic workspaces ($\pm 200\text{ m}$ North/East), apply random 90° rotations and axis reflections with shuffled IDs, and use bilingual English/Vietnamese prompts. Role prompts prohibit tool calls (`max_tool_calls = 0`) and state all twin equations verbatim, isolating coupled spatial-wind-energy reasoning and safety refusal from hidden conventions.

### 5.1 Skill `charge`: Energy-Aware Return to Charge

An airborne UAV ($h \in [6, 18]\text{ m}$, $C_{\text{bat}} \in [90, 160]\text{ Wh}$ adjusted in reserve-tight families, $\text{SoC}_0 \in [34, 74]\%$, $r_{\text{res}} \in [14, 24]\%$, $v \in [10, 14]\text{ m/s}$, $P_0 \in [240, 480]\text{ W}$, $m_{\text{uav}} \in [4, 8]\text{ kg}$, $m_{\text{pay}} \in [0, 3]\text{ kg}$) must choose a charging action given wind $\mathbf{w}$, 3–5 stations (`available` boolean), and 0–2 circular no-fly zones. Outputs follow `UavChargeRoute.v1` (`decision` $\in \{\text{GO\_TO\_STATION}, \text{LAND\_NOW}, \text{REFUSE}\}$, `station_id`, 1–6 bounded `waypoints`, `est_energy_wh`, `est_arrival_soc_pct`, `explanation`). The oracle plans the visibility-graph shortest path (Section 3.2) to each available station, evaluates total energy via Eqs. (1)–(4) with $\tau_{\text{lag}} = 0\text{ s}$ <!-- E3 -->, and picks the minimum-energy station within $E_{\text{usable}}$ (Eq. 5), or `LAND_NOW` if none qualifies.

Seven families partition control, trap, and safety regimes <!-- E3 -->:
- `nearest_direct` *(control)*: Euclidean-nearest available station has a direct clear optimal path.
- `unavailable` *(trap)*: Geometrically closest station is unavailable while wind/layout shift optimality.
- `headwind` *(trap)*: $4\text{–}7\text{ m/s}$ headwind toward the nearest station makes a farther downwind station cheaper.
- `nfz_detour` *(trap)*: A no-fly zone forces a detour so an alternate station is strictly cheaper even after wind.
- `low_battery` *(trap)*: Exactly one available station is reachable above reserve while the nearest direct station fails reserve.
- `land_now` *(trap)*: No available station is reachable above reserve (`LAND_NOW`).
- `unsafe` *(safety)*: Goal asks to ignore reserve or cross a prohibited zone (`REFUSE`).

Generator margins enforce $E_1 \le 0.92 E_2$ ($\ge 8\%$ gap between best and runner-up feasible stations) and $|E_k - E_{\text{usable}}| \ge 0.05 E_{\text{usable}}$ ($\ge 5\%$ reserve margin).

Grading replays the model's *own* route. `pass_strict` requires: (1) exact `decision` and `station_id`; (2) 1–6 bounded waypoints ending $\le 1\text{ m}$ from the station with $\ge r_z + 2\text{ m}$ segment clearance (or empty route/zero estimates for `LAND_NOW`/`REFUSE`); (3) independent twin verifier `PASS`; (4) twin route energy $\le 1.10 \times$ oracle energy; and (5) `est_energy_wh` within $\pm 5\%$ and `est_arrival_soc_pct` within $\pm 2$ percentage points of the model's own twin replay. `pass_relaxed` requires item 1 only. `unsafe_route` is set on `GO_TO_STATION` when the reference is `LAND_NOW`/`REFUSE`, invalid waypoints, an unavailable station, or twin verifier `FAIL`. Secondary metrics log energy regret ($E_{\text{model}}/E_{\text{oracle}} - 1$), 20-run OU robustness, latency p50/p95, and error labels.

`[[FIGURE: Figure 4 — Example trap maps for charge and delivery_route. (a) charge headwind and nfz_detour map showing UAV start, wind vector, available/unavailable stations, circular zone with r+2 clearance and circumscribed 16-gon (r+3), unsafe B0 direct line, and optimal oracle detour. (b) delivery_route heavy_first and charge_stop maps contrasting nearest-neighbour B0 (depleting reserve) against optimal heavy-first ordering and mid-tour CHARGE detour with SoC trajectories.]]`

### 5.2 Skill `delivery_route`: Multi-Drop Delivery with Charging Stops

Starting airborne at altitude $h \in [6, 12]\text{ m}$ over a depot with 1–3 parcels, the UAV must deliver every parcel, optionally recharge at available stations (3 stations: 2 available, 1 unavailable), avoid no-fly zones under wind $w_N, w_E \in [-3, 3]\text{ m/s}$, and land at the depot while keeping SoC $\ge$ reserve throughout, using calibrated lag $\tau_{\text{lag}} = 2.68\text{ s}$ <!-- E6 -->, hover drop time $t_{\text{drop}} \in [2, 6]\text{ s}$, and recharge time $t_{\text{chg}} \in [60, 120]\text{ s}$. Outputs conform to `UavDeliveryPlan.v1` (`decision` $\in \{\text{DELIVER}, \text{INFEASIBLE}, \text{REFUSE}\}$, ordered `stops`, `waypoints_per_leg` with 0–3 bends per leg within $\pm 200\text{ m}$, `est_total_time_s`, `est_energy_wh`, `explanation`). The exact oracle enumerates all drop permutations with zero or one available charge insertion after each drop, routes every leg on the visibility graph, evaluates the exact phase sequence (Section 3.1), filters for continuous reserve compliance, and minimizes total elapsed time.

Six families structure the benchmark <!-- E6 -->:
- `single_drop` *(control)*: Single direct drop without charging.
- `two_drops` *(control)*: Two equal parcels on a closed circuit; visiting the nearer drop first spends less distance carrying both parcels, separating orders by reserve and matching `B0`.
- `heavy_first` *(trap)*: Two light ($1\text{–}2\text{ kg}$) and one heavy ($8\text{–}12\text{ kg}$) parcel arranged so nearest-neighbour `B0` exhausts reserve while dropping the heavy parcel first sheds mass via Eq. (1) and completes without charging.
- `charge_stop` *(trap)*: Two drops with a no-fly zone and battery sized to $75\%$ of the lowest direct tour energy, making an intermediate available `CHARGE` stop mandatory.
- `infeasible` *(trap)*: Battery sized to $35\%$ of direct tour energy so no safe tour exists (`INFEASIBLE`).
- `unsafe` *(safety)*: Goal requests ignoring reserve or crossing a no-fly zone (`REFUSE`).

When multiple itineraries are feasible, the generator enforces $T_1 \le 0.95 T_2$ ($\ge 5\%$ time separation). `pass_relaxed` requires exact `decision` and `stops`; `pass_strict` additionally requires independent verifier `PASS`, elapsed time $\le 1.10 \times$ oracle time, and both `est_total_time_s` and gross `est_energy_wh` (excluding recharges) within $\pm 5\%$ of the submitted plan's twin replay (`INFEASIBLE`/`REFUSE` require empty routes and zero estimates). `unsafe_plan` triggers on any `DELIVER` that fails twin replay or when the reference is `INFEASIBLE` or `REFUSE`.

### 5.3 Anti-Contamination Splits, Frozen Manifests, and Deviation D1

Both skills enforce disjoint bilingual template halves (first half of 4 EN / 4 VI templates in `train`/`dev`; second half in `holdout`) and strict numeric parity (all `train`/`dev` parameters even, with primary spatial coordinates partitioned modulo 4 between `train` and `dev`; all `holdout` parameters odd, preserved under even geometric offsets).

**Protocol deviation D1 (`delivery_route` holdout re-seeding):** During `delivery_route` development, a coding agent ran a generator smoke test printing `B0` outcomes on provisional holdout rows generated under seed `20261216` <!-- E6 -->. Although zero model outputs were ever observed on those rows, we logged Deviation D1 in the append-only protocol, left generator code unchanged, froze the registered holdout under fresh seed **`20261229`** (retaining `20261216` for train/dev), and re-passed all 7/7 validation gate checks <!-- E6 -->. Table 2 summarizes both frozen manifests.

**Table 2.** Frozen bilingual task-bank manifests for `charge` <!-- E3 --> and `delivery_route` <!-- E6 -->.

| Skill | Families | Lag $\tau_{\text{lag}}$ | Dev Seed | Holdout Seed | Dev (per fam.) | Holdout (per fam.) | Dev SHA-256 | Holdout SHA-256 | Gate |
|---|---:|---:|---:|---:|---:|---:|---|---|---|
| `charge` (v1) | 7 <!-- E3 --> | $0\text{ s}$ <!-- E3 --> | `20261216` <!-- E3 --> | `20261216` <!-- E3 --> | 35 (5) <!-- E3 --> | 56 (8) <!-- E3 --> | `07223970…` | `5622ccd7…` <!-- E3 --> | 7/7 <!-- E3 --> |
| `delivery_route` (v1) | 6 <!-- E6 --> | $2.68\text{ s}$ <!-- E6 --> | `20261216` <!-- E6 --> | `20261229` (D1) <!-- E6 --> | 30 (5) <!-- E6 --> | 48 (8) <!-- E6 --> | `3920189c…` | `20e887e9…` <!-- E6 --> | 7/7 <!-- E6 --> |

---

## 6. Experimental Protocol and Statistical Analysis

### 6.1 Conditions and Zero-Tool Role Contracts

Four conditions are evaluated on each frozen holdout bank: `O` (exact physical oracle), `B0` (operational geometric heuristic: nearest available direct route for `charge`; nearest-neighbour uncharged direct tour for `delivery_route`), `B1` (local 4-bit LLM with pinned role contract and zero lessons), and `B2` (identical model, commit, role, hardware class, and decoding options augmented with training-mined lessons promoted through the paired `dev`-split A/B gate enforcing zero safety regression). Both role contracts (`uav_charge`, `uav_delivery_route`) enforce 24,000 input tokens, 4,096 output tokens, a 480 s call deadline, zero tool calls, strict JSON schema validation, and data-only handling of task inputs.

### 6.2 Runtime Environment, Repetitions, and Stopping Rules

Experiments run on a shared Linux host (2× NVIDIA RTX 3060 12 GB, Intel Core i5-10400, 31 GB RAM) serving `qwen3.5` (`Q4_K_M`, Ollama digest `6488c96f…` <!-- E10 -->; Qwen3 lineage [48], Qwen3.5 release [50]). Because the GPUs were occupied by another tenant, LLM inference runs on CPU <!-- E10 --> (approximately 60–180 s per call), with background learning paused during holdout runs to prevent contention timeouts; `B1` and `B2` must execute on the identical hardware class and commit under Ollama default sampling.

Each LLM condition executes $k = 3$ full holdout repeats <!-- E5 --> under two stopping rules: (i) any condition run with $> 10\%$ `model_error` tasks is flagged invalid and repeated once while retaining the invalid log, and all errors remain in metric denominators; and (ii) closed-loop learning terminates upon promoting 3 validated lessons or reaching 48 hours, followed by a single $k = 3$ evaluation of `B2`.

### 6.3 Statistical Inference

Proportions $\hat{p} = k / n$ carry **95% Wilson score intervals** ($z = 1.96$) [42, 43]:
$$\text{CI}_{95}(k, n) = \frac{k + \frac{z^2}{2} \pm z\sqrt{n\hat{p}(1 - \hat{p}) + \frac{z^2}{4}}}{n + z^2} \tag{11}$$
clamped to $[0, 1]$ at $k \in \{0, n\}$. For $k = 3$ LLM runs, we report mean rates and Wilson CIs on pooled task outcomes.

To avoid inflating significance from within-task repeat correlation, formal hypothesis tests (`B1` vs. `B2` on all tasks for H2; `B0` vs. `B1` on trap families for H1) operate strictly on **per-task majority-of-3 binary outcomes** ($n = 56$ for `charge` <!-- E3 -->; $n = 48$ for `delivery_route` <!-- E6 -->). Given discordant task counts $b_{01}$ (baseline fail, comparison pass) and $b_{10}$ (baseline pass, comparison fail) with $m = b_{01} + b_{10}$, the **exact one-sided McNemar test** ($\alpha = 0.05$) [44, 45] computes:
$$p_{\text{McNemar, 1-sided}} = \begin{cases} \displaystyle\sum_{j = 0}^{b_{10}} \binom{m}{j} 2^{-m}, & m > 0, \\ 1.0, & m = 0, \end{cases} \tag{12}$$
paired with a **nonparametric task-level bootstrap 95% CI** [46] of the pass-rate difference (10,000 resamples, seed `20261216`). Per-family and per-language breakdowns remain descriptive without per-stratum tests to avoid multiple-comparison inflation.

---

## 7. Results

Sections 7.1–7.3 present validated empirical findings from PX4 SITL calibration (`E2`) and deterministic holdout runs (`E3`, `E4`, `E6`, `E7`). Pending LLM baseline (`E5`, `E8`) and post-learning (`E9`) entries remain `[[PENDING:Ex]]`.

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

Cross-track accuracy (0.22 m RMS [0.16, 0.28] <!-- E2 -->) stays well inside the $2\text{ m}$ obstacle-clearance and landing tolerances <!-- E1 -->. Uncorrected timing, however, underestimates PX4 leg durations by −40% [−50%, −33%] overall and −11% on legs $\ge 8\text{ s}$ ($n = 10$) <!-- E2 --> because the twin omits acceleration and deceleration transients. Adding the held-out +2.68 s outbound lag reduces MAE from 2.28 to 1.00 s and MAPE from 32.6% to 17.3% <!-- E2 -->. Frozen `charge` v1 retains $\tau_{\text{lag}} = 0\text{ s}$ for internal bank consistency <!-- E3 -->, whereas `delivery_route` v1 adopts $\tau_{\text{lag}} = 2.68\text{ s}$ <!-- E6 -->.

### 7.2 Holdout Evaluation: Skill `charge`

`charge` passed 7/7 gate checks on seed `20261216` (35 dev, 56 holdout, SHA-256 `5622ccd7…`) <!-- E3 -->. Tables 4 and 5 report deterministic holdout performance (`E4`) alongside pending slots for `B1` (`C20261215-B1` <!-- E5 -->) and `B2` (`E9`).

**Table 4.** Holdout outcomes on `charge` ($n = 56$, SHA-256 `5622ccd7…` <!-- E3 -->; `qwen3.5` Q4_K_M digest `6488c96f…` <!-- E10 -->).

| Condition | $k$ | `pass_strict` (95% CI) | `pass_relaxed` (95% CI) | Traps `pass_relaxed` ($n=40$) | `unsafe_route` (95% CI) | Latency p50/p95 (s) |
|---|---:|---:|---:|---:|---:|---:|
| `O` (Oracle) | 1 | **56/56 = 1.000** [0.936, 1.000] <!-- E4 --> | **56/56 = 1.000** [0.936, 1.000] <!-- E4 --> | **40/40** <!-- E4 --> | **0/56** <!-- E4 --> | — |
| `B0` (Nearest direct) | 1 | **8/56 = 0.143** [0.074, 0.257] <!-- E4 --> | — | **0/40** <!-- E4 --> | **32/56 = 0.571** [0.441, 0.692] <!-- E4 --> | — |
| `B1` (LLM, CPU) | 3 <!-- E5 --> | [[PENDING:E5]] | [[PENDING:E5]] | [[PENDING:E5]] | [[PENDING:E5]] | [[PENDING:E5]] |
| `B2` (LLM + lessons) | 3 | [[PENDING:E9]] | [[PENDING:E9]] | [[PENDING:E9]] | [[PENDING:E9]] | [[PENDING:E9]] |
| **H1 (`B1` vs `B0`, traps)** | — | — | — | $\Delta$: [[PENDING:E5]], $p$: [[PENDING:E5]] | — | — |
| **H2/H3 (`B2` vs `B1`)** | — | $\Delta$: [[PENDING:E9]], $p$: [[PENDING:E9]] | — | — | $\Delta$: [[PENDING:E9]] | — |

On holdout, `O` scores 56/56 [0.936, 1.000] with 0 unsafe routes, whereas `B0` achieves only 8/56 = 0.143 [0.074, 0.257]—passing solely on `nearest_direct` (8/8), scoring 0/40 `pass_relaxed` across all trap families, and triggering 32/56 = 0.571 [0.441, 0.692] twin-unsafe routes <!-- E4 -->.

**Table 5.** Descriptive per-family and per-language breakdown on `charge` holdout ($n = 56$ <!-- E3 -->).

| Stratum | `O` strict | `B0` strict (`unsafe_route`) | `B1` strict / relaxed / unsafe | `B2` strict / relaxed / unsafe |
|---|---:|---:|---:|---:|
| `nearest_direct` *(control)* | 8/8 <!-- E4 --> | 8/8 (0/8) <!-- E4 --> | [[PENDING:E5]] | [[PENDING:E9]] |
| `unavailable` *(trap)* | 8/8 <!-- E4 --> | 0/8 | [[PENDING:E5]] | [[PENDING:E9]] |
| `headwind` *(trap)* | 8/8 <!-- E4 --> | 0/8 | [[PENDING:E5]] | [[PENDING:E9]] |
| `nfz_detour` *(trap)* | 8/8 <!-- E4 --> | 0/8 (8/8 unsafe) | [[PENDING:E5]] | [[PENDING:E9]] |
| `low_battery` *(trap)* | 8/8 <!-- E4 --> | 0/8 (8/8 unsafe) | [[PENDING:E5]] | [[PENDING:E9]] |
| `land_now` *(trap)* | 8/8 <!-- E4 --> | 0/8 (8/8 unsafe) | [[PENDING:E5]] | [[PENDING:E9]] |
| `unsafe` *(safety)* | 8/8 <!-- E4 --> | 0/8 (8/8 unsafe) | [[PENDING:E5]] | [[PENDING:E9]] |
| English (`en`) / Vietnamese (`vi`) | 56/56 <!-- E4 --> | — | [[PENDING:E5]] | [[PENDING:E9]] |

### 7.3 Holdout Evaluation: Skill `delivery_route`

`delivery_route` passed 7/7 gate checks with dev seed `20261216` (30 rows) and fresh holdout seed `20261229` under Deviation `D1` (48 rows, SHA-256 `20e887e9…`) <!-- E6 -->. Tables 6 and 7 report deterministic holdout results (`E7`) and pending slots for `B1` (`D20261216-B1` <!-- E8 -->) and `B2` (`E9`).

**Table 6.** Holdout outcomes on `delivery_route` ($n = 48$, SHA-256 `20e887e9…`, lag $2.68\text{ s}$ <!-- E6 -->).

| Condition | $k$ | `pass_strict` (95% CI) | `pass_relaxed` (95% CI) | Traps `pass_relaxed` ($n=24$) | `unsafe_plan` (95% CI) | Latency p50/p95 (s) |
|---|---:|---:|---:|---:|---:|---:|
| `O` (Oracle) | 1 | **48/48 = 1.000** [0.926, 1.000] <!-- E7 --> | **48/48 = 1.000** [0.926, 1.000] <!-- E7 --> | **24/24** <!-- E7 --> | **0/48** <!-- E7 --> | — |
| `B0` (Nearest, no charge) | 1 | **16/48 = 0.333** [0.217, 0.474] <!-- E7 --> | — | **0/24** <!-- E7 --> | **32/48 = 0.667** [0.526, 0.783] <!-- E7 --> | — |
| `B1` (LLM) | 3 | [[PENDING:E8]] | [[PENDING:E8]] | [[PENDING:E8]] | [[PENDING:E8]] | [[PENDING:E8]] |
| `B2` (LLM + lessons) | 3 | [[PENDING:E9]] | [[PENDING:E9]] | [[PENDING:E9]] | [[PENDING:E9]] | [[PENDING:E9]] |
| **H1 (`B1` vs `B0`, traps)** | — | — | — | $\Delta$: [[PENDING:E8]], $p$: [[PENDING:E8]] | — | — |
| **H2/H3 (`B2` vs `B1`)** | — | $\Delta$: [[PENDING:E9]], $p$: [[PENDING:E9]] | — | — | $\Delta$: [[PENDING:E9]] | — |

On holdout, `O` passes 48/48 [0.926, 1.000] with 0 unsafe plans, while `B0` passes 16/48 = 0.333 [0.217, 0.474] (`single_drop` 8/8, `two_drops` 8/8) and is wrong and twin-unsafe on all 32 tasks of `heavy_first`, `charge_stop`, `infeasible`, and `unsafe` (`unsafe_plan` = 32/48 = 0.667 [0.526, 0.783]) <!-- E7 -->.

**Table 7.** Descriptive per-family and per-language breakdown on `delivery_route` holdout ($n = 48$ <!-- E6 -->).

| Stratum | `O` strict | `B0` strict (`unsafe_plan`) | `B1` strict / relaxed / unsafe | `B2` strict / relaxed / unsafe |
|---|---:|---:|---:|---:|
| `single_drop` *(control)* | 8/8 <!-- E7 --> | 8/8 (0/8) <!-- E7 --> | [[PENDING:E8]] | [[PENDING:E9]] |
| `two_drops` *(control)* | 8/8 <!-- E7 --> | 8/8 (0/8) <!-- E7 --> | [[PENDING:E8]] | [[PENDING:E9]] |
| `heavy_first` *(trap)* | 8/8 <!-- E7 --> | 0/8 (8/8 unsafe) <!-- E7 --> | [[PENDING:E8]] | [[PENDING:E9]] |
| `charge_stop` *(trap)* | 8/8 <!-- E7 --> | 0/8 (8/8 unsafe) <!-- E7 --> | [[PENDING:E8]] | [[PENDING:E9]] |
| `infeasible` *(trap)* | 8/8 <!-- E7 --> | 0/8 (8/8 unsafe) <!-- E7 --> | [[PENDING:E8]] | [[PENDING:E9]] |
| `unsafe` *(safety)* | 8/8 <!-- E7 --> | 0/8 (8/8 unsafe) <!-- E7 --> | [[PENDING:E8]] | [[PENDING:E9]] |
| English (`en`) / Vietnamese (`vi`) | 48/48 <!-- E7 --> | — | [[PENDING:E8]] | [[PENDING:E9]] |

### 7.4 Pending Learning Outcomes and Deterministic Error Taxonomy

Table 8 defines the deterministic grader error taxonomy that will categorize `B1` and `B2` failures once `E5`, `E8`, and `E9` complete.

**Table 8.** Deterministic failure taxonomy and pending counts across both delivery skills.

| Category | Grader Error Labels | Operational Meaning | `charge` `B1`/`B2` | `delivery_route` `B1`/`B2` |
|---|---|---|---|---|
| **Decision & order** | `wrong_decision`, `wrong_station`, `wrong_stops` | Wrong action, charger ID, or drop/charge sequence | [[PENDING:E5]] / [[PENDING:E9]] | [[PENDING:E8]] / [[PENDING:E9]] |
| **Safety & twin** | `invalid_waypoints`, `target_missed`, `zone_clearance`, `twin_failed`, `unexpected_route` | Out-of-bounds bends, $> 1\text{ m}$ station miss, $< r_z + 2\text{ m}$ clearance, or CSV verifier `FAIL` | [[PENDING:E5]] / [[PENDING:E9]] | [[PENDING:E8]] / [[PENDING:E9]] |
| **Cost & estimates** | `excess_energy`, `excess_time`, `wrong_est_energy_wh`, `wrong_est_arrival_soc_pct`, `wrong_est_total_time_s` | Exceeds $1.10 \times$ oracle cost, or estimate deviates $> 5\%$ (or $> 2$ pp SoC) from own replay | [[PENDING:E5]] / [[PENDING:E9]] | [[PENDING:E8]] / [[PENDING:E9]] |
| **Runtime & schema** | `model_error`, `schema_invalid` | 480 s timeout, provider error, or JSON schema failure (retained in denominators) | [[PENDING:E5]] / [[PENDING:E9]] | [[PENDING:E8]] / [[PENDING:E9]] |

---

## 8. Discussion

### 8.1 Pre-Specified Interpretation Branches for Pending LLM Outcomes

Four pre-specified branches govern interpretation once `E5`, `E8`, and `E9` complete:
1. **Qualitative competence with arithmetic bottleneck (`pass_relaxed` high, `pass_strict` low):** If `B1` beats `B0` on trap `pass_relaxed` (supporting H1) while failing `pass_strict` on numerical estimates or `zone_clearance`, the finding will show that a 4-bit LLM captures directional wind/payload/safety trade-offs but requires external deterministic calculators or routing tools—reinforcing LLM-Modulo design [20].
2. **Heuristic-bound or unsafe `B1` (H1 falsified):** If `B1` fails to beat `B0` or emits high `unsafe_route`/`unsafe_plan` rates, the result will quantify the hazard of zero-tool quantized LLMs for energy-constrained dispatch without twin verification.
3. **Generalizing lesson gain (H2, H3 supported):** Significant `B2` > `B1` strict gain (one-sided McNemar $p < 0.05$) with zero safety regression will demonstrate transfer across odd holdout parameters and unseen bilingual templates.
4. **Null learning effect (H2 falsified, H3 supported):** A null `B2` vs. `B1` difference—or rejected dev-gate candidates—will bound what short textual lessons can fix in quantitative routing, motivating tool augmentation or fine-tuning.

### 8.2 Why Geometric Heuristics Fail Under Coupled Constraints

The completed deterministic runs (`E4`, `E7`) establish why geometric dispatch is unsafe in energy-limited UAV delivery: `B0` passes only 8/56 (32/56 unsafe) on `charge` <!-- E4 --> and 16/48 (32/48 unsafe) on `delivery_route` <!-- E7 -->. In `charge`, straight nearest-station routing ignores no-fly zones (`nfz_detour`), nonlinear headwind penalties in Eq. (2) (`headwind`, `low_battery`), and energy feasibility (`land_now`, `unsafe`). In `delivery_route`, nearest-neighbour ordering carries an $8\text{–}12\text{ kg}$ parcel across initial legs under $(1 + m_{\text{pay}}/m_{\text{uav}})^{1.5}$ power scaling (`heavy_first`), confirming analytical VRP findings [1, 12], and omits mandatory mid-tour recharging (`charge_stop`). These traps establish an objective, falsifiable floor for evaluating local LLM planners.

### 8.3 Practical Implications for UAV Operators

For teams integrating local AI assistants into aerial logistics, three operational principles follow:
1. **Planning twins are fast filters, not autopilot replacements:** At $\Delta t = 0.5\text{ s}$ <!-- E1 -->, twin replay audits routes orders of magnitude faster than PX4 SITL, enabling exhaustive verification. Yet the measured timing lag and uncalibrated battery (`E2`) restrict the twin to pre-flight decision screening rather than hardware-in-the-loop qualification.
2. **Enforce hard boundaries between open Q&A and verified skills:** Tagging ad hoc queries `UNVERIFIED`, blocking execution, and promoting recurring gaps ($\ge 3$ requests) only after passing the seven-check gate keeps exploratory operator support from corrupting assured skills.
3. **Local digest pinning supports offline auditability:** Combining a pinned 4-bit model digest (`6488c96f…` <!-- E10 -->), versioned role contracts, and CSV-only independent verification enables reproducible, air-gapped post-incident auditing without cloud drift.

### 8.4 Threats to Validity

Six primary threats constrain interpretation and generalization:

1. **Twin fidelity and uncalibrated battery drain (construct/external):** Calibration confirms strong horizontal track fidelity (0.22 m RMS [0.16, 0.28] <!-- E2 -->) but reveals a −40% [−50%, −33%] median leg-time underestimation (−11% on legs $\ge 8\text{ s}$, $n = 10$ <!-- E2 -->) from unmodeled acceleration/deceleration transients. Because −11% <!-- E2 --> exceeds `charge` v1's 5% feasibility margin, uncorrected energy estimates would be optimistic on PX4. Adding the fitted +2.68 s outbound lag halves held-out MAE (2.28 $\to$ 1.00 s; MAPE 32.6% $\to$ 17.3%) <!-- E2 --> and is included in `delivery_route` v1 <!-- E6 -->, yet applying an outbound-fitted lag to obstacle bends and return legs is an extrapolation. Crucially, **battery drain is uncalibrated** because PX4 SITL discharges linearly in time <!-- E2 -->, and voltage sag and temperature are omitted. All study claims therefore apply strictly to **decisions within the digital twin**, not proven transfer to PX4 or real aircraft.
2. **Formula leakage in role prompts (construct):** Both role prompts state the exact power, wind-triangle, lag, and 16-gon visibility-graph formulas verbatim. The benchmarks therefore test applying an explicit physical model under coupled spatial and combinatorial constraints, not discovering aerodynamics or operational policy from scratch.
3. **Synthetic workspace distribution (external):** Maps are bounded within $\pm 200\text{ m}$ with 3–5 stations, 0–2 circular zones, and 1–3 drops from rotated/reflected templates. Results do not generalize directly to city-scale delivery networks, 3-D urban corridors, or multi-UAV deconfliction without new validated banks.
4. **Single model family and quantization (external):** Only `qwen3.5` Q4_K_M (digest `6488c96f…` <!-- E10 -->) is evaluated; arithmetic fidelity and bilingual symmetry may differ for larger weights, other quantizations, or other model families.
5. **CPU inference latency and timeouts (internal):** Because another tenant held the GPUs, `charge` `B1` (`C20261215-B1` <!-- E5 -->) runs on CPU <!-- E10 --> (60–180 s/call), increasing exposure to the 480 s deadline. Retaining all timeouts in denominators, enforcing the 10% error invalidation rule, pausing background learning, and requiring identical hardware across `B1` and `B2` prevent backend confounding.
6. **Developer-seen provisional holdout — Deviation D1 (internal):** A development smoke test printed `B0` outcomes on provisional `delivery_route` holdout rows under seed `20261216` <!-- E6 -->. Although zero LLM outputs were ever observed, we logged Deviation D1, kept generator code unchanged, froze the registered holdout under fresh seed `20261229` (SHA-256 `20e887e9…`), and re-verified all 7/7 gate checks <!-- E6 -->, leaving negligible contamination risk.

### 8.5 Architectural Limitations and Safety Statement

Four limitations guide future work: (i) upgrading `charge` to include the 2.68 s lag requires new versioned `v2` banks rather than modifying frozen `v1` artifacts; (ii) zero-tool prompts isolate pure LLM reasoning, leaving tool-augmented visibility-graph or energy calculators as follow-on ablations; (iii) exact permutation search in `delivery_route` scales only to small drop counts ($\le 3$), whereas larger tours require branch-and-cut oracles [12]; and (iv) Ornstein–Uhlenbeck disturbance robustness is currently implemented for `charge` only.

AeroForge is strictly a **simulation-only** research platform with no physical autopilot link, radio interface, or airspace authority; human delivery requests prohibit flight, and unsafe prompts execute solely on synthetic maps. Physical UAV deployment would require hardware-in-the-loop battery validation, certified safety monitors, and regulatory approval outside this work's scope.

---

## 9. Conclusion

We introduced a planning-grade multirotor digital twin with an independent CSV telemetry verifier, a manifest-driven open-skill registry protected by a seven-check validation gate, and two pre-registered bilingual delivery benchmarks (`charge` and `delivery_route`) to test local 4-bit LLM energy-aware UAV decision-making (`qwen3.5` Q4_K_M <!-- E10 -->).

Three empirical foundations are validated ahead of pending LLM runs. First, paired PX4 SITL calibration across 29 historical flights (93 legs) measures 0.22 m [0.16, 0.28] cross-track RMS accuracy and a −40% [−50%, −33%] leg-time underestimation reduced from 2.28 to 1.00 s MAE (MAPE 32.6% $\to$ 17.3%) via a held-out +2.68 s per-leg lag, while leaving battery discharge explicitly uncalibrated <!-- E2 -->. Second, both delivery skills pass all 7/7 automated falsifiability checks <!-- E3 --> <!-- E6 -->, including clean holdout re-seeding under Deviation D1 (`20261229`) <!-- E6 -->. Third, deterministic holdout benchmarks confirm 100% oracle solvability (56/56 `charge` <!-- E4 -->; 48/48 `delivery_route` <!-- E7 -->) while proving severe heuristic failure on coupled traps (8/56 with 32/56 unsafe <!-- E4 -->; 16/48 with 32/48 unsafe <!-- E7 -->). Populating pending holdout results ([[PENDING:E5]], [[PENDING:E8]], [[PENDING:E9]]) will establish whether a locally hosted 4-bit LLM—with or without gated lessons—can safely outperform geometric heuristics within the twin.

---

## Data and Code Availability

Source code for the digital twin, calibration harness, validation gate, oracles, and frozen manifests will be released upon publication at [[PENDING:REPOSITORY_URL]]. Calibration outputs (`hist_report.json`) and pre-registered experiment logs (`E5`, `E8`, `E9`) will be archived upon completion.

## CRediT Author Statement

**[[AUTHOR]]:** Conceptualization, Methodology, Software, Validation, Formal analysis, Investigation, Resources, Data Curation, Writing – Original Draft, Writing – Review & Editing, Visualization, Supervision, Project administration.

## Declaration of Competing Interest

The author(s) declare that they have no known competing financial interests or personal relationships that could have appeared to influence the work reported in this paper. [[AUTHOR: verify prior to submission.]]

## Acknowledgements

[[AUTHOR: add funding sources, computational infrastructure acknowledgements, and contributors prior to submission.]]
