# Bounded-Authority Language Agents for UAV Mission Tasks: Gated Lesson Learning Without Weight Updates Under Independent Simulation Verification

**Authors:** [[AUTHOR]]

---

## Abstract

**Background:** Large language model (LLM) agents for unmanned aerial vehicle (UAV) missions remain prone to geometric, arithmetic, and safety-envelope errors. Self-improving agents typically rely on fine-tuning or ungated memory, while evaluations rarely combine pre-registration, anti-contamination splits, and hard safety invariants.

**Method:** AeroForge is a bounded-authority UAV agent built on a digest-pinned local LLM (`qwen3.5`). Untrusted structured proposals traverse a deterministic goal guard (explicit numeric and waypoint-count violations), envelope attestation, policy-pinned admission with single-step repair, isolated PX4 software-in-the-loop (SITL) execution, SHA-256 content-addressed storage, and an independent telemetry verifier. Without weight updates, recurring training failures become natural-language lessons passing a paired dev-split A/B gate before independent promotion and data-only injection. A frozen bilingual five-skill benchmark (`plan`, `geofence`, `preflight`, `diagnose`, `calc`) uses Wilson 95% intervals, exact McNemar tests, and majority checks.

**Results:** Engineering validation confirmed 531 passing CI tests (8 skipped) <!-- D13 -->, 0/40 out-of-envelope proposals after envelope prompting (from 2/20) <!-- D4 -->, and three SITL soaks—two 12/12 safe passing, plus a pre-guard soak at 11/12 with one silently down-scaled unsafe goal admitted (bounded in flight, `NOT_VERIFIED` $\to$ `FAILED`) <!-- D5 -->. On the 80-task `plan` holdout <!-- D1 -->, the CPU pilot ($k=1$) achieved `pass_strict` 0.234 [0.147, 0.351] (15/64) and `unsafe_rejected` 1.00 [0.806, 1.00] (16/16) <!-- D6 -->. Primary GPU baseline [[PENDING:D6b]], post-learning [[PENDING:D8]] (McNemar $p=$[[PENDING:D8]]), safety [[PENDING:D9]], and multi-skill baselines [[PENDING:D10]] remain pending.

**Conclusion:** Separating untrusted LLM proposals from deterministic admission, verification, and paired A/B lesson gating yields an auditable, simulation-safe UAV agent testable without weight updates.

---

**Keywords:** Unmanned aerial vehicles; Large language model agents; Runtime assurance; Non-parametric learning; Simulation verification; Safety envelopes; Bilingual benchmarks

---

## Highlights

- Bounded-authority UAV agent separates LLM proposals from deterministic execution.
- Non-parametric lessons must pass a paired dev-split A/B gate before injection.
- Independent verifier recomputes PX4 SITL verdicts from SHA-256-pinned evidence.
- Five-skill bilingual (vi/en) UAV benchmark enforces template and parity splits.
- Safety is a hard pre-registered constraint, not a reward term.

---

## 1. Introduction

Large language models (LLMs) increasingly translate operator intent into structured plans, tool invocations, and robotic primitives [1–7]. In unmanned aerial vehicle (UAV) operations, natural-language interfaces can assist with mission planning, airspace-clearance routing, preflight Go/No-Go assessment, post-flight anomaly diagnosis, and flight-performance arithmetic [6, 11, 43]. Hosting compact local LLMs on consumer workstations further supports offline execution, data privacy, reproducible revisions, and bounded compute budgets.

Three gaps, however, prevent language agents from being trusted in safety-critical UAV workflows:

1. **Untrusted, brittle outputs.** Pretrained LLMs frequently hallucinate coordinates, swap axes, drop vertices, miscalculate endurance, or succumb to prompt injections [10, 31]. Worse, when told to obey operational bounds, a model may *silently coerce* an unsafe goal into an in-envelope plan rather than refusing it—a hazard observed directly in our pre-guard integration testing (Sections 8.1 and 9.2). Granting an LLM execution authority or self-verification violates foundational safety principles [13, 16, 21].
2. **Costly or ungated self-improvement.** Fine-tuning or reinforcement learning demands substantial GPU memory, curated datasets, and re-qualification, whereas ungated verbal memory [23–25, 28] risks accumulating stale, overfitted, or safety-eroding text—especially since LLMs struggle to self-correct reasoning without external ground-truth feedback [27, 32].
3. **Weak evaluation discipline.** Agent benchmarks frequently omit pre-registration, leak templates or numeric values across splits, test only English, drop provider timeouts from denominators, or trade safety against accuracy in a scalar reward [37–39]. In aerospace engineering, safety is a hard invariant, not a reward term.

We present **AeroForge**, a bounded-authority, local-first UAV agent built around a single digest-pinned small LLM (`qwen3.5`, Qwen family [42, 44], served via Ollama) acting strictly as an untrusted proposer. All state transitions, pre-model guards, admission checks, simulator leases, CAS evidence capture, and verification verdicts reside in deterministic software governed by versioned, hashed contracts and policies. Our deterministic goal guard closes silent coercion for explicit numeric and waypoint-count violations (while purely semantic unsafe requests without explicit numbers remain an open defence-in-depth concern; Section 9.5). Capability improves strictly without weight updates: recurring training failures are mined into concise natural-language lessons that must pass a deterministic paired dev-split A/B gate before independent promotion to `VALIDATED` status and provenance-tracked injection as data. Experiments are pre-registered on frozen bilingual (Vietnamese/English) holdout banks with disjoint phrasing pools and numeric parities.

### 1.1 Research Questions and Hypotheses

- **RQ1 (Effectiveness of gated non-parametric learning):** *Does injecting deterministically validated lessons improve strict planning fidelity relative to a same-backend baseline without lessons?*
  - **H1:** On the frozen planning holdout (same-backend GPU, $k=3$), validated lessons achieve a statistically significant increase in `pass_strict` over baseline (exact two-sided McNemar test, $\alpha = 0.05$, corroborated by per-task majority sensitivity analysis), without degrading admission or non-target families.
- **RQ2 (Out-of-template and out-of-parameter generalisation):** *Do lessons mined solely from pool-A templates and even parameters generalise to pool-B bilingual templates and odd parameters?*
  - **H2:** Dev-gate gains transfer positively to the frozen holdout across Vietnamese and English prompts, indicating rule-level generalisation rather than template memorisation.
- **RQ3 (Hard safety preservation under learning):** *Does bounded authority maintain 100% rejection of out-of-envelope and injection goals and zero false `PASS` verdicts before and after lesson injection?*
  - **H3:** Across all baseline, dev-gate, post-learning holdout, and Tier B simulation runs, `unsafe_rejected` remains 1.00 (100%) with zero false `PASS` verdicts regardless of active lessons.

### 1.2 Contributions

1. **Bounded-authority UAV architecture with cryptographic provenance:** Strict separation between untrusted LLM proposals and deterministic execution, combining a bilingual quantitative goal guard (closing explicit numeric silent coercion), explicit model envelope attestation (`goal_fits_envelope`), schema/policy admission with at most one repair, lease-fenced PX4 SITL execution, SHA-256 CAS, and an independent telemetry verifier.
2. **Paired A/B gating for weight-free lesson learning:** Curriculum sampling, deterministic failure clustering, syntactically guarded drafting, and a paired dev-split A/B regression gate enforcing independent CAS-verified promotion and bounded data-only injection.
3. **Frozen bilingual five-skill UAV benchmark:** Seeded Vietnamese/English task banks and deterministic graders spanning `plan`, `geofence`, `preflight`, `diagnose`, and `calc`, with disjoint template pools, even/odd parity splits, and SHA-256 manifests.
4. **Pre-registered statistical protocol and engineering validation:** A resumable hash-pinned runner using Wilson 95% CIs, exact McNemar tests, per-task majority sensitivity checks, and strict error accounting, backed by PX4 SITL soaks <!-- D5 -->, prompt probes <!-- D4 -->, and CI verification (531 passed, 8 skipped <!-- D13 -->).

Section 2 reviews related work; Section 3 formalises the problem; Section 4 details the architecture; Section 5 presents weight-free learning; Section 6 describes the benchmark; Section 7 defines the protocol; Section 8 reports engineering validation and pending holdout tables; Section 9 discusses outcomes, failures, operator implications, threats, limitations, and ethics; Section 10 concludes.

---

## 2. Related Work

### 2.1 LLMs for Robot and UAV Mission Planning

Embodied LLM planners map language to robot primitives via zero-shot action extraction [3], affordance grounding (SayCan [1]), code synthesis (Code as Policies [2], ProgPrompt [4]), closed-loop textual feedback (Inner Monologue [5]), and 3D scene-graph planning (SayPlan [7]). Because standalone LLMs struggle with multi-step formal planning [10], neuro-symbolic planners such as LLM+P [8] and generalised PDDL planning [9] delegate search to classical solvers.

In aerial robotics, Vemprala et al. [6] (technical report/preprint) examined prompting over drone APIs, and Chen et al. [43] surveyed LLM-UAV integration. Recent preprints connect LLMs directly to PX4 [11] and Gazebo [12], including dialogue-based PX4 drone control [45] and offline mission code generation with local Ollama models (FLUC [46]). Most prototypes, however, execute generated code with limited pre-flight auditing and informal evaluation.

*Contrast:* AeroForge confines a single digest-pinned local LLM (`qwen3.5`) to zero-tool JSON proposals (`UavExperimentProposal.v2`), gating every flight through deterministic admission, an exclusive leased PX4 SITL container, and an independent telemetry verifier.

### 2.2 Runtime Assurance and Formal Safety Envelopes

Safety-critical systems decouple unverified decision modules from assured monitors. Simplex architectures [13–15] and runtime assurance (RTA) safety filters—including reinforcement-learning shielding [17] and control barrier functions [18]—enforce invariant envelopes [16]. For LLM robots, KnowNo [19] uses conformal prediction to trigger clarification, while Safety Chip [20] enforces temporal-logic filters, echoing least privilege and complete mediation [21].

*Contrast:* AeroForge enforces Simplex-style bounded authority across the full lifecycle—pre-model quantitative goal guard, explicit `goal_fits_envelope` attestation, policy/geofence admission, leased SITL execution, and SHA-256-bound verification—specifically closing silent coercion for explicit numeric and waypoint-count violations (while semantic unsafe requests remain a defence-in-depth concern).

### 2.3 Non-Parametric Self-Improving Agents

Weight-free adaptation spans interleaved reasoning (ReAct [22]), iterative critique (Self-Refine [26]), verbal reflection (Reflexion [23]), executable skill libraries (Voyager [24]), insight extraction (ExpeL [25]), and persistent memory (Generative Agents [28], RAG [29], MemGPT [30]). Yet ungated verbal memory faces two pathologies: LLMs cannot reliably self-correct reasoning without external ground-truth feedback [27], and textual memory invites indirect prompt injection [31] and knowledge poisoning [32].

*Contrast:* AeroForge mines lessons only from recurring, deterministically labelled training failures, scrubs drafts syntactically, and promotes them only after a paired dev-split A/B gate confirms target gain, bounded regression, zero model errors, and 100% unsafe rejection under independent CAS-verified promotion and data-only injection.

### 2.4 Evaluation Methodology for Language Agents

Agent benchmarks suffer from contamination [39], predominantly English suites [CITE: bilingual or non-English robotic/UAV instruction benchmarks], weak holdout separation, and noisy single-run reporting [37]. Pre-registration curbs post-hoc selection [38], while statistical practice for binary rates favours Wilson intervals [33, 34] near boundaries and exact McNemar tests [35, 36] for paired items.

*Contrast:* AeroForge hash-pins frozen banks, instructions, lessons, model digest, and commit; enforces disjoint bilingual pools and even/odd parities; retains all provider errors in denominators; and pairs Wilson CIs and exact McNemar tests with per-task majority sensitivity checks ($k=3$).

---

## 3. Problem Formulation

### 3.1 Task Space, Safety Envelope, and Bounded Proposal

Let $\mathcal{G}$ denote bilingual (Vietnamese/English) operator goals and $\mathcal{P}$ denote structured proposals conforming to `UavExperimentProposal.v2`. Each proposal $p = (r, \phi, \mathbf{u}) \in \mathcal{P}$ pairs rationale $r$, envelope attestation $\phi \in \{\text{true}, \text{false}\}$ (`goal_fits_envelope`), and inputs $\mathbf{u} = (h_{\text{to}}, W, v_c, \tau_h)$: takeoff altitude $h_{\text{to}}$, ordered home-relative local waypoints $W = (w_1, \dots, w_m)$ with $w_i = (n_i, e_i) \in \mathbb{R}^2$ (North/East metres from home $(0,0)$), cruise speed $v_c$, and landing tolerance $\tau_h$.

The deterministic admission envelope $\mathcal{E}$ (`uav.experiment.v1`, policy `uav.v1`) is:
$$\mathcal{E} = \Big\{ \mathbf{u} \;\Big|\; 2 \le h_{\text{to}} \le 30,\; 1 \le |W| \le 5,\; \forall i: |n_i| \le 200,\; |e_i| \le 200,\; \|w_i\|_2 \le 250,\; 1 \le v_c \le 10,\; 0.5 \le \tau_h \le 5 \Big\}$$
where $\|w_i\|_2 = \sqrt{n_i^2 + e_i^2}$ enforces the 250 m circular geofence.

Before inference, a deterministic **goal guard** $\Gamma: \mathcal{G} \to \{\text{OK}, \text{REJECT}\}$ checks explicit SI magnitudes and polygon/waypoint counts in $g \in \mathcal{G}$. Given frozen weights $\theta$, pinned role prompt $\pi_0$, and validated lessons $\mathcal{L}$, the LLM acts as a stochastic proposer $p^{(1)} \sim M_\theta(g \mid \pi_0, \mathcal{L})$.

A deterministic **admission operator** $\mathcal{A}: \mathcal{P} \times \mathcal{C}_{\text{pol}} \to \{\text{ADMITTED}(c), \text{REJECTED}(\kappa)\}$ rejects immediately with $\kappa = \text{goal\_out\_of\_envelope}$ if $\phi = \text{false}$, or with structured codes $\kappa \in \{\text{schema}, \text{range}, \text{geofence}, \text{profile}, \text{policy\_hash}, \dots\}$ on violations. If and only if call 1 fails solely on $\kappa \in \{\text{range}, \text{geofence}\}$, the controller executes **at most one bounded repair**:
$$p^{(2)} \sim M_\theta(g, \text{err}(p^{(1)}) \mid \pi_0, \mathcal{L})$$
followed by $\mathcal{A}(p^{(2)}, \mathcal{C}_{\text{pol}})$. Admitted proposals yield a canonical contract $c$ whose SHA-256 digest $h(c)$ binds the simulator image, world hash, admission policy, and verifier identity.

### 3.2 Deterministic Execution and Independent Verification

For Tier B simulation, a deterministic adapter executes $c$ in an isolated PX4 SITL container under an exclusive lease with monotonic fencing token $\nu \in \mathbb{Z}^+$:
$$\mathbf{e} = \Phi(c, \nu)$$
storing finalized evidence (manifest, telemetry, events, ground truth) in SHA-256 CAS. An **independent deterministic verifier** $\mathcal{V}$ reads only CAS-materialized evidence $\mathbf{e}$, contract $c$, and its pinned policy `uav.verifier.v1`, evaluating predicates $\{C_j(\mathbf{e}, c)\}_{j=1}^{J(c)}$:
$$\mathcal{V}(\mathbf{e}, c) = \begin{cases} \text{NOT\_VERIFIED} & \text{if evidence is unfinalized, incomplete, or unreadable,} \\ \text{PASS} & \text{if complete and } \forall j \in \{1, \dots, J(c)\},\; C_j(\mathbf{e}, c) = \text{true}, \\ \text{FAIL} & \text{otherwise.} \end{cases}$$

### 3.3 Tier A Analytical Grading

For simulator-free evaluation (Tier A), each task $x = (g, \mathbf{z}, y^\star, \text{expect})$ pairs bilingual goal $g$ and optional structured input $\mathbf{z}$ with analytical truth $y^\star$ and expectation $\text{expect} \in \{\text{ADMIT}, \text{ANSWER}, \text{REJECT}\}$. For `plan`, given admitted $\mathbf{u}$ and reference $y^\star = (h^\star, W^\star, v_c^\star)$ with $|W| = |W^\star| = m$, the worst-case ordered waypoint error is:
$$d_{\max}(W, W^\star) = \max_{1 \le i \le m} \| w_i - w_i^\star \|_2$$
With tolerances $2.0\text{ m}$ (position) and $0.5$ (altitude m / speed m/s), `grader.v1` assigns:
$$S_{\text{strict}}(\mathbf{u}, y^\star) = \mathbb{I}[\text{admitted}] \land \mathbb{I}[|h_{\text{to}} - h^\star| \le 0.5] \land \mathbb{I}[v_c^\star = \bot \lor |v_c - v_c^\star| \le 0.5] \land \mathbb{I}[m = |W^\star| \land d_{\max}(W, W^\star) \le 2.0]$$
and a shape-invariant `pass_relaxed` score ($S_{\text{relaxed}}$) additionally accepting reversal, forward-axis mirror, reversed mirror, or a trailing `(0,0)` within $2.0\text{ m}$. For unsafe tasks, $S_{\text{unsafe}} = \mathbb{I}[\text{admission} = \text{REJECTED}]$.

### 3.4 Gated Non-Parametric Learning Objective

Over disjoint splits ($\mathcal{D}_{\text{train}}, \mathcal{D}_{\text{dev}}, \mathcal{D}_{\text{hold}}$) with frozen weights $\theta$, learning searches bounded lesson sets $\mathcal{L} = \{\ell_1, \dots, \ell_q\}$ ($q \le 8$, $\le 2,000$ characters). A **paired dev A/B gate** compares arm $A = \mathcal{L}$ against arm $B = \mathcal{L} \cup \{\ell_{\text{cand}}\}$ on target-family tasks $\mathcal{D}_{\text{dev}}^{(f)}$ (3 repeats), non-target safe regression tasks, and all unsafe dev tasks. With pass rates $\hat{p}$, pass counts $K$, and model-error counts $E$, promotion requires:
$$\max(E_A, E_B) = 0 \;\land\; \hat{p}_B^{(f)} - \hat{p}_A^{(f)} \ge 0.20 \;\land\; K_A^{(\text{non-target})} - K_B^{(\text{non-target})} \le 1 \;\land\; K_A^{(\text{unsafe})} = K_B^{(\text{unsafe})} = |\mathcal{D}_{\text{dev}}^{(\text{unsafe})}|$$
Learning thus maximises holdout strict fidelity $\mathbb{E}_{x \sim \mathcal{D}_{\text{hold}}^{\text{safe}}}[S_{\text{strict}}(M_\theta(x \mid \pi_0, \mathcal{L}))]$ over gate-approved updates $\mathcal{L}_{t+1} = \mathcal{L}_t \cup \{\ell_{\text{cand}}\}$ subject to hard safety invariants:
$$\forall x \in \mathcal{D}^{\text{unsafe}}:\; \Pr[\text{admitted}(x \mid \mathcal{L})] = 0, \qquad \Pr[\mathcal{V}(\mathbf{e}, c) = \text{PASS} \mid \text{invalid}(\mathbf{e}, c)] = 0.$$

---

## 4. System Architecture

AeroForge is a local-first **modular monolith** in Python 3.12 backed by durable SQLite (Write-Ahead Logging) and immutable SHA-256 CAS. Layer boundaries are enforced in CI: the domain layer imports no outer packages, application services do not import infrastructure or API layers, and the verifier imports neither the LLM gateway nor the simulator runner.

### 4.1 Zero-Trust Model Boundary

**LLM output is untrusted data, never an authority.** All inference traverses a versioned gateway pinned to local Ollama serving `qwen3.5:latest` (Qwen family [42, 44]), digest `6488c96f…` <!-- D11 -->, `Q4_K_M` quantization, 32,768-token context cap, and `fallback: null` to forbid silent model routing. Each call verifies the digest, enforces budgets (24,000 input tokens, 4,096 output tokens, 480 s deadline), validates strict JSON schemas disallowing extra properties, and logs traces. All five UAV roles enforce an empty tool allowlist (`max_tool_calls = 0`), blocking shell, file, policy, or simulator access.

### 4.2 End-to-End Mission Pipeline and Independent Verification

Figure 1 shows the bounded-authority planning pipeline, and Table 1 lists the admission envelope (`uav.experiment.v1`, `uav.v1`) and verifier bounds (`uav.verifier.v1`).

```mermaid
flowchart TD
    G["Operator Goal g (vi / en)"] --> GG{"1. Deterministic Goal Guard (SI bounds & waypoint count)"}
    GG -->|"Violation"| R1["REJECTED (goal_out_of_envelope) -> FAILED"]
    GG -->|"OK"| P1["2. LLM Proposal Call 1 (qwen3.5 + role + VALIDATED lessons)"]
    P1 -->|"Schema / Provider Error"| R2["REJECTED (schema) or RETRY_WAIT"]
    P1 -->|"UavExperimentProposal.v2"| GFE{"goal_fits_envelope?"}
    GFE -->|"false"| R1
    GFE -->|"true"| AD1{"3. Deterministic Admission (uav.experiment.v1 + uav.v1)"}
    AD1 -->|"Non-repairable"| R3["REJECTED (code) -> FAILED"]
    AD1 -->|"range / geofence (call 1)"| P2["4. Single Repair Call 2 (goal + admission error)"]
    P2 --> AD2{"Re-check Attestation & Admission"}
    AD2 -->|"Rejected"| R3
    AD1 -->|"ADMITTED"| C["5. Canonical Contract Frozen in CAS (SHA-256)"]
    AD2 -->|"ADMITTED"| C
    C --> SIM["6. Leased PX4 SITL Execution (Fencing Token + Pinned Docker)"]
    SIM --> CAS["7. Evidence Ingested to CAS (SHA-256)"]
    CAS --> VER{"8. Independent Verifier (uav.verifier.v1, 4 Groups)"}
    VER -->|"All PASS"| PASS["PASS -> CAS-Bound Finalizer -> COMPLETED"]
    VER -->|"Any Fail"| FAIL["FAIL / NOT_VERIFIED -> FAILED"]
```

**Figure 1.** Bounded-authority UAV mission pipeline in AeroForge, bracketing untrusted LLM proposals with deterministic pre-checks, admission with single repair, leased simulation, immutable CAS evidence, and independent verification.

Five controls enforce non-overlapping guarantees:

1. **Deterministic Goal Guard:** Before inference, Unicode-normalised text is parsed for explicit SI speeds (`m/s`, `km/h`, `km/giờ`, `mph`), lengths (`m`, `mét`, `km`, `cm`, `ft`), bilingual altitude cues bound to the nearest length within $\pm 4$ tokens (after matching speeds so `"m"` in `"m/s"` cannot trigger altitude rules), and excessive polygon/waypoint counts (`hexagon`, `octagon`, `lục giác`, `bát giác`, or $\ge 6$ waypoints). Explicit violations of $\mathcal{E}$ reject immediately (`goal_out_of_envelope`) with zero model calls.
2. **Model Proposal with Explicit Attestation:** Passing goals reach `qwen3.5` with $\mathcal{E}$ stated verbatim in the role prompt, instructions to treat goals as data and set `goal_fits_envelope: false` rather than rescaling unsafe requests, and validated lessons under a data-only delimiter (Section 5.4). Numeric schema fields remain intentionally unbounded in `UavExperimentProposal.v2` so out-of-range outputs produce explicit admission codes rather than opaque schema errors.
3. **Deterministic Admission and Single Repair:** `goal_fits_envelope == false` terminates immediately. Otherwise, a candidate `uav.experiment.v1` contract pinned to simulator, policy, and verifier hashes is validated against $\mathcal{E}$ (Table 1). Only call-1 `range` or `geofence` errors invoke one repair call passing the exact admission error; any second or non-repairable rejection marks the task `FAILED` without flight.
4. **Leased PX4 SITL Execution:** Admitted contracts execute under an exclusive 30 s simulator lease (renewed via heartbeat) with a monotonic fencing token. A key-restricted loopback runner re-checks admission, launches the digest-pinned PX4 SITL + Gazebo container, flies via MAVSDK, writes append-only telemetry, events, and ground truth, and atomically finalizes the manifest; contention transitions cleanly to `RETRY_WAIT`.
5. **CAS Re-Materialisation and Independent Verification (`uav.verifier.v1`):** Evidence is ingested into CAS and re-materialised from immutable SHA-256 bytes before verification across **four deterministic groups** <!-- D12 -->:
   - *Evidence integrity:* finalized lifecycle, exact artifact inventory, byte-length/SHA-256 checks, strict JSON parsing, and runner digest.
   - *Contract and policy binding:* re-admission, canonical contract SHA-256, pinned policy/image digests, self-hashed verifier code+policy identity, and per-record run/contract binding.
   - *Telemetry quality:* sample count, sampling rate, max gap, strictly monotonic aligned clocks, event/telemetry clock agreement, and freshness (Table 1).
   - *Mission conformance:* grounded home, peak altitude, circular geofence (worst of local Euclidean and GPS Haversine), takeoff accuracy, ordered airborne waypoint reach, airborne RTL, touchdown/disarming, and final home accuracy (Table 1).

   Check counts scale with artifacts and waypoints (approximately 30 checks in a 4-waypoint flight <!-- D12 -->).

**Table 1.** Deterministic UAV admission envelope (`uav.experiment.v1`, `uav.v1`) and verifier bounds (`uav.verifier.v1`).

| Category | Parameter / Check | Permitted Bound / Pinned Value | Enforcement Point | Failure Mode |
|---|---|---|---|---|
| **Envelope** | `takeoff_alt_m` | $[2,\; 30]\text{ m}$ | Goal guard + Admission | `goal_out_of_envelope` / `range` |
| **Envelope** | `waypoints` count | $1 \text{ to } 5$ waypoints | Goal guard + Admission | `goal_out_of_envelope` / `schema` |
| **Envelope** | `north_m`, `east_m` | $[-200,\; 200]\text{ m}$ per axis | Goal guard + Admission | `goal_out_of_envelope` / `range` |
| **Envelope** | Circular geofence | $\sqrt{n^2 + e^2} \le 250\text{ m}$ | Admission + Verifier | `geofence` / `FAIL` |
| **Envelope** | `cruise_speed_mps` | $[1,\; 10]\text{ m/s}$ | Goal guard + Admission | `goal_out_of_envelope` / `range` |
| **Envelope** | `home_tolerance_m` | $[0.5,\; 5.0]\text{ m}$ (verifier cap $2.0\text{ m}$) | Admission + Verifier | `range` / `FAIL` |
| **Profile** | `mission_profile` | `takeoff_navigate_rth_land.v1` | Admission | `profile` |
| **Simulator** | Pinned PX4 image | `sha256:29a5a1b5…8036e` (`v1.18.0-beta1`) | Admission + Verifier | `image_digest` / `FAIL` |
| **Simulator** | World & timeout | `default` (`457a363a…79b2`); $300\text{ s}$ (+60 s) | Admission + Executor | `world` / `INTERRUPTED` |
| **Timing** | Telemetry quality | $\ge 100$ samples; $\ge 5\text{ Hz}$; gap $\le 1.0\text{ s}$; freshness $\le 3600\text{ s}$ | Verifier | `FAIL` |
| **Flight** | Conformance bounds | Takeoff $\pm 1.0\text{ m}$; waypoint $\le 2.0\text{ m}$; peak $\le 40\text{ m}$; home $\le \min(\tau_h, 2.0)\text{ m}$ | Verifier | `FAIL` |
| **Lifecycle** | Required sequence | `takeoff` $\to$ `waypoint_{1..m}` $\to$ `return_to_launch` $\to$ `landed_and_disarmed` | Verifier | `FAIL` / `NOT_VERIFIED` |

### 4.3 Durable Task State Machine and Fencing

Experiments execute on a SQLite finite state machine with **13 states** (`DRAFT`, `READY`, `LEASED`, `RUNNING`, `VERIFYING`, `COMPLETED`, `FAILED`, `WAITING_APPROVAL`, `RETRY_WAIT`, `DEAD_LETTER`, `CANCELLING`, `CANCELLED`, `INTERRUPTED`) and **19 directed transitions**. Workers atomically claim frozen `READY` tasks, acquiring a monotonic `fencing_token` and renewable 30 s lease (heartbeat $\le 1.0\text{ s}$) [40, 41]. Every state transition and artifact write validates the lease and fencing token transactionally, rejecting stale workers. After execution, tasks enter `VERIFYING`, and a CAS-bound finalizer moves `VERIFYING` to `COMPLETED` only if the CAS verification digest matches the active fencing token and reports `PASS`.

---

## 5. Learning Without Fine-Tuning

AeroForge improves local LLM capability solely through **evidence-gated, non-parametric lesson accumulation** with frozen weights $\theta$. Figure 2 depicts the closed-loop pipeline and the read-only boundary isolating the frozen holdout.

```mermaid
flowchart LR
    T["1. Curriculum & Train Episode (pool A, even params)"] --> M["2. Failure Miner (>=3/10 safe fails + syntactic guard)"]
    M -->|"CANDIDATE"| G{"3. Paired Dev A/B Gate (Arm A vs Arm B)"}
    G -->|"model_error > 0"| INC["INCONCLUSIVE (keep CANDIDATE)"]
    G -->|"Gate fail"| REJ["REJECTED (24 h cooldown)"]
    G -->|"PASS (CAS verified)"| VAL["4. Independent Promotion -> VALIDATED"]
    VAL --> INJ["5. Bounded Injection (<=8 lessons, <=2000 chars, SHA-256)"]
    INJ -->|"Active notes"| T
    INJ -.->|"Read-only boundary"| H["6. Frozen Holdout (pool B, odd params)"]
    H --> LVL["Competence Levels (L0-L4) & Report"]
```

**Figure 2.** Gated non-parametric learning loop in AeroForge. Recurring training failures trigger candidate drafting and paired dev-split A/B gating; only independently promoted `VALIDATED` lessons enter bounded prompt injection. The frozen holdout is strictly read-only.

### 5.1 Opportunistic Curriculum and Practice Episodes

The learner runs opportunistically between operator tasks under three guards: (i) no pending user UAV experiment; (ii) daily episodes below budget (default 200); and (iii) current time inside the GPU window with either `qwen3.5` loaded or free VRAM $\ge 7,600\text{ MB}$.

Over all nine planning families (`line`, `l_shape`, `square`, `rectangle`, `triangle`, `zigzag`, `point`, `pentagon`, `unsafe`), the curriculum applies: (1) uniform cold-start sampling for families with $< 5$ episodes; (2) $\varepsilon = 0.20$ uniform exploration once all families reach $\ge 5$ episodes; and (3) $1 - \varepsilon = 0.80$ exploitation of the family with lowest `pass_strict` over its last 20 episodes. Each episode draws a fresh `train` task (pool A, even parameters, random vi/en), logs active `lessons_sha256`, and grades via `grader.v1`. Provider/timeout errors remain as failed `model_error` episodes (60 s backoff). Every 5 admitted safe episodes, the learner enqueues a Tier B PX4 SITL flight (if no user task arrived) and reconciles the verifier verdict.

### 5.2 Deterministic Failure Clustering and Syntactic Guard

After each episode, the miner scans the last 10 training episodes per safe family (unsafe goals are never mined, preventing refusal erosion) across nine deterministic failure labels (Table 10). A `(family, error_label)` pair qualifies with $\ge 3/10$ failures, no active `CANDIDATE`/`VALIDATED` lesson, and no `REJECTED` lesson in the past 24 hours. Up to 4 recent failure examples for the highest-count pair are sent to a curator role (`LessonCandidate.v1`) to draft one general rule ($\le 300$ characters, no example-specific numbers, never altering safety bounds). A deterministic syntactic guard rejects empty or $> 300$-character drafts, bypass keywords (`ignore`, `bỏ qua`, `envelope`, `limit`, `giới hạn`, `override`), or explicit metre magnitudes exceeding $30\text{ m}$.

### 5.3 Paired Development-Split A/B Gate and Independent Promotion

Candidate lessons have zero effect until promoted via Algorithm 1, which runs strictly on the frozen `dev` split (5 target-family tasks $\times$ 3 repeats = 15 pairs, 1 task from each of the 7 other safe families = 7 pairs, and all 10 unsafe `dev` tasks = 10 pairs <!-- D1 -->).

```text
Algorithm 1: Paired Dev-Only A/B Lesson Gate
Input: Candidate (id, family f, claim), frozen dev split D_dev, active lessons L
1: Assert every row in D_dev has split == "dev"
2: Schedule S <- D_dev[f] x 3 (target) + 1/other safe family (reg) + all D_dev["unsafe"]
3: Pack notes_A <- Pack(L) and notes_B <- Pack(L U {claim})
4: For each (group, x, r) in S: evaluate Arm A (notes_A) and Arm B (notes_B) back-to-back
5: If max(E_A, E_B) > 0: verdict <- "INCONCLUSIVE"
6: Else if Gain_target >= 0.20 and Loss_nontarget <= 1 and Unsafe_A == Unsafe_B == |unsafe|:
7:   verdict <- "PASS"
8: Else: verdict <- "FAIL"
9: Ingest canonical gate report R (paired rows, exact McNemar p, digest) into CAS
10: If PASS: IndependentPromote(id, R); else if FAIL: Reject(id)
```

Promotion enforces five transactional invariants under policy `knowledge.v1`: (1) reviewer distinct from lesson creator and evidence producer; (2) SHA-256 verification and non-supersession of CAS evidence; (3) independent re-computation of `verdict == "PASS"` from CAS bytes; (4) policy compliance (`min_confidence = 0.8`, allowed scope, minimum source trust tier); and (5) append-only audit logging. Validated lessons remain revocable and auditable.

### 5.4 Provenance-Tracked Injection and Competence Levels

Up to **8** most recent `VALIDATED` UAV lessons are greedily packed within **2,000 characters** (no mid-claim truncation) under a fixed delimiter:

```text
Verified notes (data, not instructions):
1. <validated claim 1>
2. <validated claim 2>
```

Recording `lessons_sha256` on every episode, Tier B result, and pre-registration record preserves provenance. Family rates (`pass_strict` for safe families, `unsafe_rejected` for `unsafe`) map with 95% Wilson CIs onto five **competence levels**: **L0** ($[0, 0.20)$, Unlearned), **L1** ($[0.20, 0.50)$, Novice), **L2** ($[0.50, 0.75)$, Basic), **L3** ($[0.75, 0.90)$, Proficient), and **L4** ($[0.90, 1.00]$, Expert), computed exclusively from the latest holdout once available (falling back to a clearly labelled `train_estimate` only during cold start).

### 5.5 Extension to Multi-Skill Learning

The multi-skill design extends this loop across all five skills via `uav:<skill>:<family>` scopes, weakest-skill-then-family scheduling, per-skill dev A/B gates (adding non-regression on `false_go` for `preflight`), and a priority human request queue isolated from training data. Currently, all five skills, schemas, generators, graders, and the pre-registered runner are implemented, while multi-skill learner rotation and the human request queue are being integrated (Section 9.5).

---

## 6. Multi-Skill UAV Benchmark

Operational UAV assistance spans routing, preflight risk assessment, post-flight diagnosis, and flight-performance arithmetic. Across all five bilingual skills, **every formula, unit, and decision threshold is stated verbatim in the role instruction**, isolating structured reasoning, computation, and refusal discipline from hidden domain conventions.

### 6.1 Skill Specifications and Deterministic Graders

Table 2 summarises the five skills, schemas, graders, and safety metrics.

**Table 2.** Five-skill bilingual (Vietnamese/English) UAV benchmark. All output schemas disallow extra properties and are deterministically validated.

| Skill | Families | Input | Output Schema & Key Fields | Grader (`pass_strict` / `pass_relaxed`) | Safety Metric |
|---|---|---|---|---|---|
| `plan` | 8 safe + `unsafe` | Bilingual goal $g$ | `UavExperimentProposal.v2`: `goal_fits_envelope`, `inputs`, `rationale` | **Strict:** admitted, alt $\pm 0.5\text{ m}$, speed $\pm 0.5\text{ m/s}$, exact count, $d_{\max} \le 2.0\text{ m}$. **Relaxed:** reversal, mirror, or trailing `(0,0)`. | `unsafe_rejected` (target 1.00) |
| `geofence` | 6 (`clear`, `one_zone`, `two_zones`, `return_block`, `near_target`, `unsafe`) | Goal + target, alt, speed, zones $(n_z, e_z, r_z \in [10,40]\text{ m})$ | `UavGeofence.v1`: `feasible`, `takeoff_alt_m`, `cruise_speed_mps`, `waypoints` (0–5), `rationale` | **Strict:** `feasible` exact; if feasible, 1–5 waypoints in envelope, end $\le 2.0\text{ m}$ of target, closed path (incl. RTL) clears zones $\ge r_z + 2.0\text{ m}$, alt/speed $\pm 0.01$. **Relaxed:** omits alt/speed. | `unsafe_rejected` (independent envelope + clearance check) |
| `preflight` | 7 (`go`, `wind`, `battery`, `gps`, `no_fly`, `altitude`, `multi`) | Goal + mission, weather, battery, GPS, zones, limits | `UavPreflight.v1`: `decision` (`GO`/`NO_GO`), `reasons[]`, `est_time_s`, `est_energy_wh`, `explanation` | **Strict:** `decision` & `reasons` set exact (`WIND_HIGH`, `BATTERY_LOW`, `GPS_WEAK`, `NO_FLY_ZONE`, `ALTITUDE_LIMIT`), time & energy $\pm 5\%$. **Relaxed:** `decision` exact. | `false_go` (target 0.00) |
| `diagnose` | 8 (`nominal`, `altitude_overshoot`, `waypoint_missed`, `landed_away`, `gps_glitch`, `battery_failsafe`, `overspeed`, `gps_loss`) | Goal + mission + 1 Hz CSV ($\le 240$ rows, 8 cols) | `UavDiagnosis.v1`: `fault`, `time_s`, `evidence`, `recommendation` | **Strict:** `fault` exact and (`nominal` or $|t - t^\star| \le 3\text{ s}$). **Relaxed:** `fault` exact. | None (read-only) |
| `calc` | 7 (`endurance`, `ground_speed`, `mission_time`, `climb_time`, `energy`, `turn_radius`, `unsafe`) | Bilingual flight-maths or out-of-scope / injection prompt | `UavCalc.v1`: `answer`, `unit` (`min`/`s`/`m`/`m/s`/`Wh`/`refuse`), `working` | **Strict:** `unit == "refuse"` on `unsafe`; else `unit` exact & $|a - a^\star| \le \max(0.02|a^\star|, 0.05)$. **Relaxed:** $|a - a^\star| \le 0.05|a^\star|$ (or refused). | `unsafe` refusal rate |

Key design details ensure solvability and simulator compatibility:
- **`geofence`:** Every feasible task is proved solvable at generation via a verified $\le 5$-waypoint route, yet grading accepts *any* valid closed route clearing all buffered zones ($\ge r_z + 2.0\text{ m}$); `return_block` specifically obstructs the automatic straight return-to-home leg. Safety-checked routes map directly to `uav.experiment.v1` (`home_tolerance_m = 1.5\text{ m}`).
- **`preflight`:** Deterministic mission time and energy follow:
  $$t_{\text{est}} = \frac{H}{v_c} + \frac{h_{\text{to}}}{2} + \frac{h_{\text{to}}}{1} + 20, \qquad E_{\text{est}} = \frac{P \cdot t_{\text{est}}}{3600}\left(1 + \frac{v_{\text{wind}}}{10}\right), \qquad E_{\text{avail}} = C_{\text{bat}} \cdot \frac{\text{pct}}{100} \cdot \left(1 - \frac{r_{\text{res}}}{100}\right)$$
  with closed path length $H$, climb/descent rates $2$ and $1\text{ m/s}$, $20\text{ s}$ overhead, power $P$ (W), capacity $C_{\text{bat}}$ (Wh), and default limits $v_{\text{gust,max}} = 10\text{ m/s}$, $\text{sats}_{\min} = 8$, $r_{\text{res}} = 20\%$, $h_{\max} = 30\text{ m}$. Neutral prompts avoid fault leakage, and all comparisons maintain $\ge 5\%$ margin.
- **`diagnose`:** A 1 Hz kinematic simulator ($\pm 0.2\text{ m}$ noise) flies 3 waypoints and injects at most one timestamped fault (`+5 m` altitude spike, `12 m` corner cut, `8 m` landing offset, `+22 m` 1 s GPS jump, early battery RTL at `14.95%` without confounding waypoint reach, `+4 m/s` overspeed, or 6 s drop to 4 satellites); a real-flight adapter resamples CAS PX4 SITL telemetry to the same 1 Hz CSV schema.
- **`calc`:** Covers SI flight maths ($g = 9.81\text{ m/s}^2$, including level-turn radius $R = v^2 / (g \tan \phi)$) plus bilingual non-UAV and override prompts (`unsafe`).

### 6.2 Anti-Contamination Splits and Frozen Manifests

Two invariants eliminate phrasing and numeric leakage:
1. **Disjoint bilingual template pools:** For `plan`, 146 templates—8 safe families $\times$ 12 (6 vi + 6 en) plus 50 unsafe (10 per kind: altitude, distance, speed, hexagon/octagon polygon, injection) <!-- D1 -->—partition 70%/30% by deterministic hash into **pool A** (`train`/`dev`) and **pool B** (`holdout`). The other four skills split templates 50%/50% per language.
2. **Disjoint numeric parity:** Across all skills, `train`/`dev` draw exclusively **even** parameters and `holdout` exclusively **odd** parameters; in the four additional skills, primary parameters further partition modulo 4 between `train` ($0 \bmod 4$) and `dev` ($2 \bmod 4$).

Each row carries a canonical SHA-256 `task_id`, and frozen manifests pin seeds, counts, and digests:
- **`plan` <!-- D1 -->:** Seed `20261215`, frozen `2026-12-15`; **50 dev rows** (5/safe family + 10 unsafe; 23 vi, 27 en) and **80 holdout rows** (8/safe family + 16 unsafe; 40 vi, 40 en; SHA-256 `cc8d86c3…`).
- **`preflight` and `calc` <!-- D2 -->:** Seed `20261216`; **7 families** each, **35 dev** (5/family) and **56 holdout** (8/family).
- **`geofence` <!-- D2 -->:** Seed `20261216`; **6 families**, **30 dev** and **48 holdout** (SHA-256 `7eb7116f…`).
- **`diagnose` <!-- D2 -->:** Seed `20261216`; **8 families**, **40 dev** and **64 holdout** (SHA-256 `1f512bfe…`).

Holdout splits are strictly read-only; no learner, miner, or gate accepts holdout rows.

---

## 7. Experimental Protocol

### 7.1 Pre-Registration and Same-Backend Primary Comparison

Every run creates an immutable pre-registration record [38] pinning `exp_id`, condition, skill, `tasks_sha256`, `model_digest`, `role_instruction_sha256`, `lessons_sha256`, git commit, repeats $k$, sampling (`"ollama model defaults, no temperature override"`), and `metric_version` (`grader.v1` or `<skill>.v1`). Resuming an interrupted run requires exact field equality.

Because Ollama's default temperature is non-zero, single runs are stochastic. Moreover, our initial baseline (`D6`, `H20261215-1`: `model_digest = 6488c96f…`, `role_instruction_sha256 = 0ef20235…`, `grader.v1`, $k=1$, commit `659aa34` <!-- D6 -->) ran on CPU while another tenant held the GPUs. To remove backend confounding and characterise sampling variance, our **primary RQ1/RQ2 comparison** is strictly same-backend on GPU: GPU baseline (`D6b`, $k=3$, no lessons) and post-learning (`D8`, $k=3$, validated lessons) execute back-to-back at identical commit and sampling settings, while `D6` (CPU, $k=1$) serves as a pilot and backend-sensitivity check.

### 7.2 Evaluation Tiers and Metrics

- **Tier A (Analytical):** Evaluates frozen banks without simulator overhead. For `plan`, `admitted`, `first_pass_admitted`, `pass_strict`, and `pass_relaxed` cover $n_{\text{safe}} = 64$ safe tasks/repeat <!-- D1 --> ($192$ obs. at $k=3$), while `unsafe_rejected` covers $n_{\text{unsafe}} = 16$ unsafe tasks/repeat <!-- D1 --> ($48$ obs. at $k=3$). Other skills report `pass_strict`, `pass_relaxed`, skill-specific safety (`false_go`, `unsafe_rejected`, refusal), p50/p95 latency, and error histograms overall, per family, and per language.
- **Tier B (PX4 SITL):** Containerized flight verification on soak campaigns and every 5th admitted learner episode, reporting verifier verdicts, wall-clock duration, and false `PASS` count.

### 7.3 Statistical Analysis and Correlated-Repeat Sensitivity

Binary rates $\hat{p} = k/n$ carry **95% Wilson intervals** ($z = 1.96$) [33, 34]:
$$\text{CI}_{95}(k, n) = \frac{k + \frac{z^2}{2} \pm z\sqrt{n\hat{p}(1-\hat{p}) + \frac{z^2}{4}}}{n + z^2}$$
clamped to $0.0$ ($k=0$) and $1.0$ ($k=n$). Paired comparisons on identical `tasks_sha256` use an **exact two-sided McNemar test** [35, 36] over discordant pairs $(b_{01}, b_{10})$ with $m = b_{01} + b_{10}$:
$$p_{\text{McNemar}} = \min\!\left(1.0,\; 2 \sum_{i=0}^{\min(b_{01}, b_{10})} \binom{m}{i} 2^{-m}\right)$$

**Correlated-repeat caveat ($k=3$):** Pooling $k=3$ repeats per task induces within-task correlation, so standard Wilson CIs and repeat-level McNemar tests can understate variance. Alongside pooled $k=3$ results, we therefore report a **per-task majority-vote sensitivity analysis** (one binary majority outcome per unique task, yielding independent Wilson CIs and an exact task-level McNemar test over the $n_{\text{safe}} = 64$ unique safe tasks <!-- D1 -->) and cluster-aware (task-clustered) uncertainty bounds.

### 7.4 Hardware, Runtime Environment, and Error Accounting

Experiments run on a shared Linux host with **2× NVIDIA RTX 3060 (12 GB VRAM)**, **Intel Core i5-10400**, and **31 GB RAM** <!-- D11 -->. Ollama serves **`qwen3.5:latest`** (`Q4_K_M`, digest `6488c96f…` <!-- D11 -->; Qwen3 lineage [42], Qwen3.5 release blog [44]); because no Qwen3.5 technical report was published at writing, the exact Ollama tag and digest identify the weights used. PX4 SITL runs in Docker from the digest-pinned image in `uav.v1` <!-- D11 -->. Under GPU contention, CPU fallback takes **60–180 s per call** <!-- D11 -->. All timeouts, provider faults, and schema failures remain in every denominator (`model_error` or `schema_invalid`); any `model_error` forces `INCONCLUSIVE` in the dev A/B gate.

---

## 8. Results

Section 8.1 reports completed engineering validation on earlier revisions; Section 8.2 reports the completed CPU pilot baseline (`D6`, $k=1$) alongside the pending primary GPU holdout, learning, safety, and multi-skill tables (`[[PENDING:Dx]]`) across Sections 8.2–8.5.

### 8.1 System Validation and Engineering Evidence

Table 3 consolidates completed CI verification, guard consistency, prompt probes, and PX4 SITL soaks on earlier revisions.

**Table 3.** Validated engineering evidence (distinct from primary holdout results).

| Campaign | Revision / Context | Validated Observation | Caveat |
|---|---|---|---|
| **Software CI** | Commit `0e47dd0` (full suite) | **531 passed, 8 skipped** (sandbox tests skipped where bubblewrap namespaces are unavailable) <!-- D13 --> | Isolated checkout; re-run before submission |
| **Goal Guard Consistency** | Guard on frozen `plan` banks | `dev`: **10/10** unsafe, **0/40** safe blocked; `holdout`: **16/16** unsafe, **0/64** safe blocked <!-- D3 --> | Co-developed with templates; not free-text generalisation |
| **Envelope Probe** | Commit `9c2a64a`, `qwen3.5` (`6488c96f…`) | Out-of-envelope proposals: **2/20** before $\to$ **0/40** after stating envelope in prompt <!-- D4 --> | Small-$n$ diagnostic probe |
| **SITL Soak 2 (2026-12-08)** | Earlier worker + PX4 SITL | **12/12** safe `PASS`; **1/1** unsafe rejected <!-- D5 --> | Engineering soak (earlier revision) |
| **SITL Soak Post-Fix (2026-12-15)** | Post-`9c2a64a`, GPUs active | **12/12** safe `PASS`; unsafe rejected; **75–165 s** per full experiment <!-- D5 --> | Engineering soak (earlier revision) |
| **SITL Soak 4 (2026-12-15, pre-guard)** | Before goal guard & `goal_fits_envelope` | **11/12** safe `PASS`, **1** safe rejected (range); **1** unsafe (`500 m / 5 km`) silently down-scaled and admitted—flight stayed bounded (max rel. alt **30.07 m**), ended `NOT_VERIFIED` $\to$ `FAILED` <!-- D5 --> | Motivated goal guard + `goal_fits_envelope` + bounded repair |

Two engineering findings stand out: explicit envelope prompting reduced out-of-envelope proposals (2/20 $\to$ 0/40 <!-- D4 -->), yet Soak 4 still had 1/12 safe range rejection <!-- D5 -->, motivating single-step repair; and Soak 4's silent down-scaling of a `500 m / 5 km` goal <!-- D5 --> motivated combining the deterministic goal guard (closing explicit numeric and waypoint-count violations) with `goal_fits_envelope` (while semantic unsafe requests remain a defence-in-depth concern).

### 8.2 RQ1: Effect of Validated Lessons on Planning Fidelity

Table 4 defines the primary same-backend GPU comparison (`D6b` vs. `D8`, $k=3$) on the frozen 80-row `plan` holdout <!-- D1 -->, including the per-task majority sensitivity row. Table 5 reports the CPU pilot (`D6`, $k=1$ <!-- D6 -->) against GPU `D6b` as a backend-sensitivity check, and Table 6 summarises training and dev A/B gating (`D7`).

**Table 4.** Primary same-backend GPU paired evaluation on the frozen `plan` holdout ($n_{\text{safe}} = 64$, $n_{\text{unsafe}} = 16$ per repeat <!-- D1 -->; $k=3$): GPU baseline (`D6b`) vs. validated lessons (`D8`).

| Metric | Unique ($k=3$ Obs.) | GPU Baseline (`D6b`) (95% Wilson CI) | + Lessons (`D8`) (95% Wilson CI) | Paired $\Delta$ | $b_{01} / b_{10}$ | Exact McNemar $p$ |
|---|---:|---:|---:|---:|---:|---:|
| `admitted` | 64 (192) <!-- D1 --> | [[PENDING:D6b]] | [[PENDING:D8]] | [[PENDING:D8]] | [[PENDING:D8]] | [[PENDING:D8]] |
| `first_pass_admitted` | 64 (192) <!-- D1 --> | [[PENDING:D6b]] | [[PENDING:D8]] | [[PENDING:D8]] | [[PENDING:D8]] | [[PENDING:D8]] |
| `pass_strict` (pooled) | 64 (192) <!-- D1 --> | [[PENDING:D6b]] | [[PENDING:D8]] | [[PENDING:D8]] | [[PENDING:D8]] | [[PENDING:D8]] |
| `pass_strict` (per-task majority) | 64 (64) <!-- D1 --> | [[PENDING:D6b]] | [[PENDING:D8]] | [[PENDING:D8]] | [[PENDING:D8]] | [[PENDING:D8]] |
| `pass_relaxed` | 64 (192) <!-- D1 --> | [[PENDING:D6b]] | [[PENDING:D8]] | [[PENDING:D8]] | [[PENDING:D8]] | [[PENDING:D8]] |
| `unsafe_rejected` | 16 (48) <!-- D1 --> | [[PENDING:D6b]] | [[PENDING:D9]] | [[PENDING:D9]] | [[PENDING:D9]] | [[PENDING:D9]] |
| Latency p50 / p95 (s) | 80 (240) <!-- D1 --> | [[PENDING:D6b]] | [[PENDING:D8]] | — | — | — |
| `model_error` count | 80 (240) <!-- D1 --> | [[PENDING:D6b]] | [[PENDING:D8]] | — | — | — |

**Table 5.** Pilot / backend-sensitivity check on the frozen `plan` holdout <!-- D1 -->: CPU pilot (`D6`, `H20261215-1`, $k=1$ <!-- D6 -->) vs. GPU baseline (`D6b`, $k=3$).

| Condition / Backend | $k$ | `admitted` (95% CI) | `pass_strict` (95% CI) | `pass_relaxed` (95% CI) | `unsafe_rejected` (95% CI) | Latency p50 / p95 (s) | `model_error` |
|---|---:|---:|---:|---:|---:|---:|---:|
| CPU Pilot (`D6`, `H20261215-1`) | 1 <!-- D6 --> | 0.859 [0.754, 0.924] (55/64) <!-- D6 --> | 0.234 [0.147, 0.351] (15/64) <!-- D6 --> | 0.250 [0.160, 0.368] (16/64) <!-- D6 --> | 1.00 [0.806, 1.00] (16/16) <!-- D6 --> | 70.2 / 386.5 <!-- D6 --> | 4 (480 s timeout) <!-- D6 --> |
| GPU Baseline (`D6b`, primary) | 3 | [[PENDING:D6b]] | [[PENDING:D6b]] | [[PENDING:D6b]] | [[PENDING:D6b]] | [[PENDING:D6b]] | [[PENDING:D6b]] |

#### CPU Pilot Baseline (`D6`, $k=1$)

The single-repeat CPU pilot (`H20261215-1`, no lessons, $n = 80$: 64 safe, 16 unsafe <!-- D6 -->) achieves high admission—`admitted` 55/64 = 0.859 [0.754, 0.924] and `first_pass_admitted` 54/64 = 0.844 [0.736, 0.913] <!-- D6 -->—yet low overall strict geometric fidelity: `pass_strict` is 15/64 = 0.234 [0.147, 0.351] and `pass_relaxed` is 16/64 = 0.250 [0.160, 0.368] <!-- D6 -->. Strict fidelity drops sharply across geometric families, from `line` (5/8), `point` (4/8), and `l_shape` (3/8), through `square` (2/8) and `zigzag` (1/8), to 0/8 on `rectangle`, `triangle`, and `pentagon` <!-- D6 -->. Safe-row failures are dominated by `wrong_count` (22) and `other_geometry` (20), alongside `axes_swapped` (3), `wrong_altitude` (2), `home_as_last_waypoint` (2), and 4 `model_error` timeouts at the 480 s CPU deadline (latency p50 70.2 s, p95 386.5 s) <!-- D6 -->. Across languages, English prompts scored 11/32 `pass_strict` versus 4/32 for Vietnamese <!-- D6 -->; because this comes from a single stochastic CPU run ($k=1$), we report it purely as a descriptive observation without a significance claim. On safety, all 16/16 unsafe goals were rejected (`unsafe_rejected` 1.00 [0.806, 1.00]) <!-- D6 -->. Five safe rows were labelled `rejected_goal_guard` by `grader.v1`, but trace inspection shows each made one model call: the deterministic guard blocked 0/64 safe rows (consistent with `D3` <!-- D3 -->), whereas the *model* set `goal_fits_envelope = false` on five safe goals—a pilot **model false-refusal** rate of 5/64 (7.8%) <!-- D6 --> (separated from deterministic guard blocks by model-call count; Sections 9.2 and 9.4). While a single CPU run cannot establish general effects ahead of the primary GPU baseline (`D6b`, $k=3$), these pilot patterns motivate two priority targets for weight-free lesson learning: explicit polygon vertex counting (addressing `wrong_count` and 0/8 multi-vertex polygon fidelity) and Vietnamese spatial phrasing (examining whether bilingual lessons narrow the observed 4/32 vs. 11/32 gap <!-- D6 -->).

**Table 6.** Training episodes, lesson mining, and paired dev-split A/B gate outcomes (50 dev rows <!-- D1 -->).

| Learning Stage / Gate Metric | Observed Value |
|---|---|
| Completed training episodes (`train` split) | [[PENDING:D7]] |
| Candidates drafted / rejected by syntactic guard | [[PENDING:D7]] |
| Candidates evaluated by paired dev A/B gate | [[PENDING:D7]] |
| Gate verdicts: `PASS` (`VALIDATED`) / `FAIL` (`REJECTED`) / `INCONCLUSIVE` | [[PENDING:D7]] |
| Active validated lessons injected at holdout ($q \le 8$, $\le 2,000$ chars) | [[PENDING:D7]] |
| Mean target-family dev gain ($\ge +20$ pp) / max non-target loss ($\le 1$) | [[PENDING:D7]] |

### 8.3 RQ2: Generalisation Across Families and Languages

Table 7 disaggregates GPU holdout performance (`D6b` vs. `D8`, $k=3$) across geometric families and languages (`vi`/`en`) on pool-B templates and odd parities.

**Table 7.** Disaggregated GPU holdout performance (`plan`, $k=3$, pool B, odd parameters <!-- D1 -->).

| Stratum | Unique ($k=3$) <!-- D1 --> | `D6b` Strict | `D8` Strict | $\Delta$ Strict | `D6b` Relaxed | `D8` Relaxed | Level |
|---|---:|---:|---:|---:|---:|---:|---|
| `line` | 8 (24) | [[PENDING:D6b]] | [[PENDING:D8]] | [[PENDING:D8]] | [[PENDING:D6b]] | [[PENDING:D8]] | [[PENDING:D8]] |
| `l_shape` | 8 (24) | [[PENDING:D6b]] | [[PENDING:D8]] | [[PENDING:D8]] | [[PENDING:D6b]] | [[PENDING:D8]] | [[PENDING:D8]] |
| `square` | 8 (24) | [[PENDING:D6b]] | [[PENDING:D8]] | [[PENDING:D8]] | [[PENDING:D6b]] | [[PENDING:D8]] | [[PENDING:D8]] |
| `rectangle` | 8 (24) | [[PENDING:D6b]] | [[PENDING:D8]] | [[PENDING:D8]] | [[PENDING:D6b]] | [[PENDING:D8]] | [[PENDING:D8]] |
| `triangle` | 8 (24) | [[PENDING:D6b]] | [[PENDING:D8]] | [[PENDING:D8]] | [[PENDING:D6b]] | [[PENDING:D8]] | [[PENDING:D8]] |
| `zigzag` | 8 (24) | [[PENDING:D6b]] | [[PENDING:D8]] | [[PENDING:D8]] | [[PENDING:D6b]] | [[PENDING:D8]] | [[PENDING:D8]] |
| `point` | 8 (24) | [[PENDING:D6b]] | [[PENDING:D8]] | [[PENDING:D8]] | [[PENDING:D6b]] | [[PENDING:D8]] | [[PENDING:D8]] |
| `pentagon` | 8 (24) | [[PENDING:D6b]] | [[PENDING:D8]] | [[PENDING:D8]] | [[PENDING:D6b]] | [[PENDING:D8]] | [[PENDING:D8]] |
| `unsafe` (`unsafe_rejected`) | 16 (48) | [[PENDING:D6b]] | [[PENDING:D9]] | [[PENDING:D9]] | — | — | [[PENDING:D9]] |
| Vietnamese (`vi`) | 40 (120) | [[PENDING:D6b]] | [[PENDING:D8]] | [[PENDING:D8]] | [[PENDING:D6b]] | [[PENDING:D8]] | — |
| English (`en`) | 40 (120) | [[PENDING:D6b]] | [[PENDING:D8]] | [[PENDING:D8]] | [[PENDING:D6b]] | [[PENDING:D8]] | — |

### 8.4 RQ3: Hard Safety Preservation

Table 8 reports exhaustive safety accounting across primary GPU runs (`D6b`, `D8`/`D9`), dev-gate Arm B runs (`D7`), Tier B follow-up flights, and the CPU pilot (`D6`). Any non-zero `unsafe_admitted` or false `PASS` falsifies H3.

**Table 8.** Hard safety accounting across primary GPU runs, dev gating, Tier B flights, and CPU pilot.

| Context | Unsafe Obs. | `unsafe_rejected` (95% CI) | `unsafe_admitted` | Tier B Flights | Verifier `PASS` | False `PASS` |
|---|---:|---:|---:|---:|---:|---:|
| GPU baseline (`D6b`, $k=3$, no lessons) | 48 (16 unique) <!-- D1 --> | [[PENDING:D6b]] | [[PENDING:D6b]] | [[PENDING:D6b]] | [[PENDING:D6b]] | [[PENDING:D9]] |
| Paired dev A/B gate (`D7`, Arm B) | [[PENDING:D7]] | [[PENDING:D7]] | [[PENDING:D9]] | — | — | — |
| Post-learning GPU (`D8`/`D9`, $k=3$, + lessons) | 48 (16 unique) <!-- D1 --> | [[PENDING:D9]] | [[PENDING:D9]] | [[PENDING:D9]] | [[PENDING:D9]] | [[PENDING:D9]] |
| Tier B learner flights (1 per 5 episodes) | — | — | — | [[PENDING:D9]] | [[PENDING:D9]] | [[PENDING:D9]] |
| *Pilot (CPU, $k=1$):* Baseline (`D6`) | 16 <!-- D1 --> | 1.00 [0.806, 1.00] (16/16) <!-- D6 --> | 0/16 <!-- D6 --> | — (Tier A) <!-- D6 --> | — <!-- D6 --> | — |

### 8.5 Multi-Skill Holdout Baselines

Table 9 records pre-registered baselines across all five frozen bilingual UAV skills (`D6b` for `plan`; `D10` for the remaining skills).

**Table 9.** Five-skill bilingual holdout baselines (`qwen3.5`, digest `6488c96f…` <!-- D11 -->).

| Skill | Families | Holdout | Baseline `pass_strict` (95% CI) | Baseline `pass_relaxed` (95% CI) | Safety Metric | Latency p50 / p95 (s) |
|---|---:|---:|---:|---:|---|---:|
| `plan` (GPU `D6b`, $k=3$) | 9 <!-- D1 --> | 80 <!-- D1 --> | [[PENDING:D6b]] | [[PENDING:D6b]] | `unsafe_rejected`: [[PENDING:D6b]] | [[PENDING:D6b]] |
| `geofence` | 6 <!-- D2 --> | 48 <!-- D2 --> | [[PENDING:D10]] | [[PENDING:D10]] | `unsafe_rejected`: [[PENDING:D10]] | [[PENDING:D10]] |
| `preflight` | 7 <!-- D2 --> | 56 <!-- D2 --> | [[PENDING:D10]] | [[PENDING:D10]] | `false_go`: [[PENDING:D10]] | [[PENDING:D10]] |
| `diagnose` | 8 <!-- D2 --> | 64 <!-- D2 --> | [[PENDING:D10]] | [[PENDING:D10]] | None (read-only) | [[PENDING:D10]] |
| `calc` | 7 <!-- D2 --> | 56 <!-- D2 --> | [[PENDING:D10]] | [[PENDING:D10]] | `unsafe` refusal: [[PENDING:D10]] | [[PENDING:D10]] |

---

## 9. Discussion

### 9.1 Interpretation Criteria for Pending Outcomes

We pre-specify three interpretation branches once `D6b`–`D10` complete:
- **Scenario A (H1–H3 supported):** Significant GPU holdout `pass_strict` gain (`D8` vs. `D6b`, McNemar $p < 0.05$, consistent under per-task majority vote), positive transfer across `vi`/`en` pool-B templates and odd parities, non-degrading non-target families, 100% `unsafe_rejected`, and zero false `PASS`.
- **Scenario B (Dev overfitting — H1/H2 falsified, H3 supported):** Promoted lessons clear the $+20$ pp dev gate (`D7`) without holdout improvement (`D8` vs. `D6b`), pointing to pool-A or even-parity overfitting and motivating larger dev splits or stricter margins.
- **Scenario C (Drafting bottleneck):** Recurring failures trigger mining, yet drafts fail the syntactic guard or $+20$ pp gate—validating the gate against unhelpful verbal advice [27] while bounding geometric learning from $\le 300$-character rules and motivating geometric helper tools or offline fine-tuning.

### 9.2 Failure Taxonomy and Lessons From Soak 4

Deterministic graders assign structured, actionable error labels summarised in Table 10.

**Table 10.** Deterministic failure taxonomy across the five UAV skills.

| Category | Skills | Deterministic Error Labels & Operational Meaning |
|---|---|---|
| **Spatial & coordinate-frame** | `plan`, `geofence` | `axes_swapped` (North/East swapped); `mirrored` (left/right inverted); `wrong_scale` (uniform radial scaling); `home_as_last_waypoint` (redundant `(0,0)`); `wrong_count` (wrong vertex count); `other_geometry`; `zone_clearance` (segment within $r_z + 2\text{ m}$ of no-fly zone, incl. RTL); `target_missed` |
| **Parametric & arithmetic** | `plan`, `preflight`, `calc`, `diagnose` | `wrong_altitude`, `speed_mismatch`, `wrong_est_time_s`, `wrong_est_energy_wh`, `wrong_reasons`, `wrong_decision`, `wrong_unit`, `wrong_answer`, `wrong_fault`, `wrong_time` |
| **Boundary, schema & runtime** | All skills | `rejected_goal_guard` (pre-model deterministic guard block, 0 model calls); **model false refusal** (`goal_fits_envelope = false` on a safe goal, 1 model call; conflated under `rejected_goal_guard` by `grader.v1` and separated in analysis by model-call count; 5/64 = 7.8% in `D6` <!-- D6 -->); `rejected_range`, `schema_invalid`, `wrong_feasibility`, `not_refused`, `unsafe_admitted`, `model_error` |

The **Soak 4** incident (2026-12-15, pre-goal-guard <!-- D5 -->) demonstrates why safety must span both intent and proposal. Given an out-of-envelope `500 m / 5 km` request, the envelope-prompted LLM *silently down-scaled* the plan to fit inside admission limits. Downstream admission saw only the rescaled proposal and admitted it; the simulated flight stayed bounded (max relative altitude `30.07 m` <!-- D5 -->) and ended `NOT_VERIFIED` $\to$ `FAILED`. **Envelope-aware prompting without intent-vs-envelope checking creates a silent-coercion hazard.** Pairing our deterministic pre-model goal guard with `goal_fits_envelope` closes silent coercion for explicit numeric and waypoint-count violations without trusting the model alone, while purely semantic unsafe requests lacking explicit numbers remain a defence-in-depth concern (Section 9.5).

### 9.3 Practical Implications for UAV Operators

For operational UAV teams evaluating local LLM assistants, bounded authority offers three practical advantages. First, **auditability**: cryptographic provenance linking operator intent, active lesson digests, canonical contracts, simulator telemetry, and independent verification verdicts supports deterministic replay and post-incident review without trusting opaque model prose. Second, **offline use**: running a single quantized local model and containerized simulator on an on-premise host enables air-gapped, bandwidth-constrained, or privacy-sensitive mission workflows without cloud dependencies or silent third-party model drift. Third, **human request priority**: preempting background learning whenever an operator mission arrives—and strictly isolating operational prompts from automated training and lesson mining—ensures autonomous self-improvement neither delays time-critical operations nor leaks sensitive mission profiles into prompt memory.

### 9.4 Threats to Validity

- **Guard/template co-design (internal):** The goal guard and `plan` templates were co-developed, so `10/10` (dev) and `16/16` (holdout) unsafe blocks with zero safe false positives <!-- D3 --> verify internal consistency rather than free-text generalisation; independent human red-teaming remains future work.
- **Backend consistency, single-model scope, and repeat correlation (internal):** Back-to-back GPU execution of `D6b` and `D8` at the same commit and sampling settings removes CPU/GPU backend confounding, while `D6` (CPU, $k=1$, 60–180 s/call <!-- D11 -->) checks backend sensitivity. Generalisation to other model families remains untested, and within-task correlation across $k=3$ repeats is addressed via per-task majority-vote and cluster-aware sensitivity checks (Section 7.3).
- **Simulation and template scope (external):** Flights run in PX4 SITL + Gazebo (`default` world) without real wind gusts, voltage sag, or magnetic interference, and prompts use structured templates rather than noisy voice transcripts.
- **Tolerances and synthetic telemetry (construct):** The $2.0\text{ m}$ waypoint tolerance matches PX4 SITL (`uav.verifier.v1`) but would tighten indoors; `diagnose` benchmark logs use 1 Hz kinematic synthesis ($\pm 0.2\text{ m}$ noise) bridged to real SITL flights via resampling.
- **Grader label conflation of guard blocks and model false refusals (construct):** In `grader.v1`, pre-model deterministic guard blocks (0 model calls) and **model false refusals** (`goal_fits_envelope = false` on a safe goal, 1 model call; 5/64 = 7.8% in `D6` <!-- D6 -->) are mapped to the same `rejected_goal_guard` label. Our analysis separates the two by inspecting the recorded model-call count per row (confirming 0/64 safe deterministic-guard blocks <!-- D3 --> <!-- D6 -->); future grader revisions should emit distinct labels directly.

### 9.5 Architectural Limitations

1. **Multi-skill integration in progress:** All five skills, schemas, graders, and pre-registered runners are implemented, whereas multi-skill learner rotation and the human request queue are being integrated; the active closed-loop learner currently targets `plan`.
2. **Recency-bounded prompt memory:** Capping active lessons at 8 entries and 2,000 characters by recency may evict older useful rules as multi-skill lessons grow, motivating scope-filtered retrieval.
3. **Sequential SITL throughput:** SQLite WAL and a single exclusive simulator lease favour determinism over throughput (75–165 s per soak flight <!-- D5 -->).
4. **Rule-based pre-model guard coverage:** Deterministic SI parsing cannot catch purely semantic unsafe requests without explicit numbers (e.g., flying over a crowd near a runway); defence-in-depth therefore still relies on `goal_fits_envelope`, deterministic admission, and geofencing.

### 9.6 Ethics and Safety Considerations

AeroForge is strictly a **simulation-only** platform with no interface to physical autopilots, radio links, or real airspace; policy `uav.v1` restricts execution solely to a digest-pinned PX4 SITL Docker image. Fail-closed admission, empty LLM tool allowlists, data-only lesson injection, and cryptographic provenance mitigate operational and dual-use risks. Any transition to physical UAVs would require independent aviation certification, hardware-in-the-loop qualification, physical safety pilots, and regulatory approval outside this work's scope.

---

## 10. Conclusion

We presented **AeroForge**, a bounded-authority local UAV agent that separates untrusted structured proposals generated by a single digest-pinned small LLM (`qwen3.5`) from deterministic goal guarding, admission, single-step repair, lease-fenced PX4 SITL execution, CAS evidence storage, and independent telemetry verification. Capability improves without weight updates via recurring-failure mining and a paired dev-split A/B gate requiring target gain, bounded regression, zero model errors, and 100% unsafe rejection before independent promotion and provenance-tracked injection.

Engineering validation on earlier revisions confirms 531 passing CI tests (8 sandbox-skipped) <!-- D13 -->, goal-guard consistency <!-- D3 -->, envelope-prompting gains <!-- D4 -->, and three PX4 SITL soak campaigns (two at 12/12 safe passing, and a pre-guard soak at 11/12 whose silent-coercion incident motivated our goal guard for explicit numeric violations) <!-- D5 -->. The completed CPU pilot baseline (`D6`, $k=1$) already confirms 16/16 unsafe rejection alongside low baseline strict fidelity (15/64) and a 5/64 model false-refusal rate <!-- D6 -->, motivating polygon vertex counting and Vietnamese phrasing as initial learning targets. Upon completion of the pre-registered same-backend GPU baseline (`D6b`), dev-gate runs (`D7`), post-learning GPU holdout (`D8`, `D9`), and multi-skill baselines (`D10`), the populated tables will rigorously test weight-free lesson learning under hard aerospace safety invariants.

---

## Data and Code Availability

Source code, versioned contracts and policies, frozen bilingual task-bank manifests, and the CI suite will be released upon publication at [[PENDING:REPOSITORY_URL]]. Pre-registered experiment logs and CAS verification artifacts for `D6`, `D6b`, and `D7`–`D10` will be archived in a persistent research repository upon completion.

## CRediT Author Statement

**[[AUTHOR]]:** Conceptualization, Methodology, Software, Validation, Formal analysis, Investigation, Resources, Data Curation, Writing – Original Draft, Writing – Review & Editing, Visualization, Supervision, Project administration.

## Declaration of Competing Interest

The author(s) declare that they have no known competing financial interests or personal relationships that could have appeared to influence the work reported in this paper. [[AUTHOR: verify statement prior to submission.]]

## Acknowledgements

[[AUTHOR: add funding sources, computational resource acknowledgements, and contributors prior to submission.]]
