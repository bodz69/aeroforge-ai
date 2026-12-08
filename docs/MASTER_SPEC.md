# AeroForge AI — Đặc tả thiết kế và triển khai

**Định hướng:** Greenfield Local-First AI Engineering Platform for UAV Simulation & Product Engineering  
**Phạm vi:** Baseline v1 · Single-host Linux · UAV simulation-only  
**Ngày chốt thiết kế:** 2026-12-05

## 1. Mục tiêu và phạm vi

AeroForge AI là nền tảng kỹ thuật local-first có khả năng tiếp nhận yêu cầu, nghiên cứu tài liệu, lập kế hoạch, viết mã, tạo tài liệu và thiết kế, sử dụng công cụ, chạy thử nghiệm, kiểm chứng kết quả và tích lũy tri thức đã xác minh. UAV simulation là domain đầu tiên; kiến trúc hỗ trợ mở rộng sang các nghiệp vụ kỹ thuật khác.

Luồng công việc chuẩn:

```text
Yêu cầu → Acceptance criteria → Research → Plan
→ Artifact/Code/Design → Test/Simulation → Evidence
→ Independent verification/review → Approval (nếu cần) → Delivery
→ Lesson candidate → Review + Regression → Validated lesson
```

Hệ thống vận hành liên tục trong phạm vi quyền hạn được phê duyệt, có khả năng phục hồi sau gián đoạn và lưu vết toàn bộ quá trình. Con người phê duyệt các yêu cầu hoặc hành động theo policy.

**Giới hạn:** UAV chỉ chạy trong môi trường mô phỏng; không điều khiển phương tiện thật, triển khai flight code lên phương tiện, surveillance xâm phạm, vũ khí hoặc fleet production. Agent không tự cấp quyền, sửa policy/verifier hay huấn luyện lại trọng số model trực tuyến.

Remote UAV v1.0.1 được giữ read-only để tham khảo và kế thừa chọn lọc. Các quyết định tái sử dụng dựa trên `PROJECT_DEEP_REVIEW.md` (commit `dc1891b`), chưa phải kết quả audit lại mã nguồn hoặc chạy test mới.

## 2. Quyết định kiến trúc (ADR)

| ADR | Quyết định baseline | Điều kiện thay đổi |
| --- | --- | --- |
| 001 | Greenfield; repo cũ read-only | Chỉ xem xét lại nếu audit chứng minh >80% code cũ đủ sạch để tái sử dụng trực tiếp |
| 002 | Modular monolith, workers và process cô lập | Có nhu cầu scale, release hoặc security boundary độc lập |
| 003 | SQLite single-host | Multi-host hoặc write contention vượt SLO đo được |
| 004 | Single orchestrator, nhiều role profile | Multi-agent thắng benchmark holdout về chất lượng, chi phí và độ tin cậy |
| 005 | Deterministic workflow nắm quyền chuyển state | Invariant |
| 006 | Learning qua knowledge promotion | Fine-tune chỉ offline sau dataset/eval/license review |
| 007 | Một UI/API thống nhất | Có product boundary độc lập |
| 008 | Model gateway trung lập với provider | Invariant |
| 009 | SQLite durable queue, lease và outbox | Throughput hoặc HA vượt khả năng single-host |
| 010 | UAV simulation-only | Điều khiển vật lý thuộc phạm vi dự án/phê duyệt khác |
| 011 | Tool gateway và sandbox; không host shell toàn quyền | Invariant |
| 012 | Evidence immutable, verifier và policy có version | Invariant |

## 3. Kiến trúc hệ thống

### 3.1. Thành phần và trách nhiệm

```text
One Web UI / HTTP API
         │
Application Core ── Domain / Policy / Approvals
         ├── SQLite: State + Durable Queue + Outbox
         ├── Artifact / Evidence Store (CAS)
         ├── Knowledge Engine: FTS + Embedding
         ├── Model Gateway ── Local Model Server
         └── Workers ── Tool Gateway ── Sandbox Processes
                  ├── Research / Code / Design / Review / Knowledge
                  └── UAV Simulation Adapter ── PX4 SITL + Gazebo + MAVSDK
                                               └── Evidence → Verifier
```

| Subsystem | Trách nhiệm |
| --- | --- |
| UI/API | Chat, project, task, artifact diff, review, experiment viewer; không chứa business rules |
| Application core | Use case, transaction, authorization, workflow, policy, approval, audit |
| Domain | Entity, invariant, state transition và contract; độc lập với framework/provider |
| Workers | Thực thi job, heartbeat, retry, cancellation, recovery |
| Agent runtime | Orchestrator, role profile, context, schema, tool selection và budget |
| Model gateway | Routing, registry, version pinning, fallback, trace và metrics |
| Knowledge engine | Ingest, retrieval, citation, provenance, lesson lifecycle |
| Tool gateway / sandbox | Typed tools, ACL, allowlist, containment, quota và isolation |
| Artifact/evidence | Content-addressed storage, revision, manifest, integrity, replay |
| UAV adapter | Thực thi experiment contract trong SITL, thu evidence |
| Verifier | Kiểm tra độc lập theo contract/policy có version, cấp verdict |
| Ops / CI / eval | Health, backup, recovery, regression và release gates |

Hướng phụ thuộc: `UI/API → application → domain`; worker dùng application/domain ports; infrastructure triển khai ports. Domain không import HTTP server, model provider hoặc PX4 SDK. Inference, simulation và sandbox chạy ngoài transaction và tách process khỏi control plane.

### 3.2. Stack baseline

| Lớp | Công nghệ |
| --- | --- |
| Control plane | Python 3.12, dependencies được lock |
| UI | Một SPA; một HTTP API |
| State / queue | SQLite WAL, `synchronous=FULL`, transaction ngắn, local filesystem |
| Artifact | Filesystem CAS, SHA-256, SQLite metadata |
| Model serving | vLLM ưu tiên NVIDIA; llama.cpp cho CPU/Apple/mixed; Ollama adapter tùy chọn |
| Retrieval | Đặc tả: SQLite FTS5 + local embedding index, reranker khi cần. Hiện thực: chỉ SQLite FTS5/BM25. |
| UAV | PX4 SITL + Gazebo + MAVSDK; pin release, image digest và world |
| Deployment | Một máy Linux, process supervisor, môi trường/container model riêng |

Pin các phiên bản đã qua kiểm thử. Gazebo đi theo release/container PX4 tương thích; baseline tham chiếu Gazebo Harmonic theo tài liệu gốc.

Chỉ bổ sung PostgreSQL/Redis khi state hoặc queue vượt SLO single-host; Kafka khi transactional outbox không đáp ứng throughput/replay; HNSW hoặc vector DB khi benchmark retrieval yêu cầu; Kubernetes khi thực sự triển khai multi-node và supervisor không đáp ứng. Graph DB và agent framework không thuộc baseline.

### 3.3. Repository

```text
aeroforge/
├── pyproject.toml
├── README.md
├── ADR/
├── src/aeroforge/
│   ├── domain/          # projects, requirements, tasks, artifacts, experiments, knowledge, policy
│   ├── application/     # commands, queries, workflows, approvals, evaluation
│   ├── infrastructure/ # db, artifacts, model_gateway, knowledge, tools, sandbox, uav, observability
│   ├── api/             # http, schemas
│   └── workers/
├── ui/
├── contracts/           # task, artifact, knowledge, uav
├── policies/
├── tests/               # unit, integration, contract, adversarial, sitl, recovery
├── evals/               # datasets, holdout, runners
└── scripts/
```

## 4. Agent runtime và model gateway

### 4.1. Orchestration

Một orchestrator chọn workflow, tạo typed task, dispatch role và xử lý result. Mọi thay đổi state thông qua application command. Role là execution profile gồm instruction, context policy, output schema, tool allowlist, budget và evaluator; nhiều role có thể dùng chung model/process.

| Role | Output | Tool và quyền | Kiểm chứng |
| --- | --- | --- | --- |
| Research | Claims, citations, uncertainty | Search/knowledge, read-only | Citation correctness |
| Planner / Reasoner | Typed plan từ requirements và evidence | Read tools | Plan validity |
| Code | Patch và rationale | Git/test trong sandbox, branch riêng | Required tests |
| Design / Artifact | Versioned document/design | Công cụ tài liệu/thiết kế trong sandbox | Schema/render checks |
| UAV Experiment | Run request từ approved contract | Simulator-only | Independent verifier |
| Reviewer | Approve/reject và findings | Read/test; không sửa artifact đang review | False PASS/FAIL |
| Knowledge Curator | Lesson candidate | Retrieval/read; không tự promote | Provenance/regression |

### 4.2. Model gateway

Chuẩn hóa request/response, structured output và tool calling giữa các provider. Registry lưu provider, model ID, exact revision, file hashes, quantization, runtime version, license, context cap, parser/tool-call mode và eval snapshot.

Ví dụ request nội bộ:

```json
{
  "model_profile": "coder_primary",
  "messages": [],
  "response_schema": "PatchProposal.v1",
  "tools": ["repo.read", "repo.patch", "test.run"],
  "budget": {"max_input_tokens": 32000, "max_output_tokens": 6000, "deadline_s": 180},
  "trace": {"task_id": "tsk_...", "attempt": 2}
}
```

Giới hạn token, deadline, tool calls và tài nguyên theo role/task; ghi trace để đánh giá và tái hiện cấu hình inference.

### 4.3. Model shortlist

| Hardware | Candidate để benchmark |
| --- | --- |
| 16 GB VRAM | 7–14B class; Qwen3-VL 4B cho vision |
| 24 GB | Qwen3-Coder-30B-A3B Q4; Qwen3-32B Q4 |
| 48 GB | 30/32B precision cao hơn; thử Qwen3-Coder-Next Q4 với offload/runtime tối ưu |
| 80 GB+ | Mistral Small 4 FP4 |
| CPU/Apple/mixed | GGUF qua llama.cpp |

Shortlist chưa phải kết quả benchmark. Q4 raw weights ước tính `params × 0.5 byte`, chưa tính KV cache, scales, runtime buffer và batching. Test context 16K/32K/64K trước; tăng khi có nhu cầu và đủ tài nguyên. Chọn model bằng chất lượng task thực tế, latency, VRAM/RAM, độ ổn định structured output và chi phí vận hành.

## 5. Knowledge engine và learning

### 5.1. Ingest và retrieval

```text
Source → SourceVersion (immutable, hash, provenance)
→ Parse / Chunk → FTS5 + Embedding (theo đặc tả) → Retrieval / Citation
→ Work evidence → LessonCandidate → Review + Regression → ValidatedLesson
```

- Nhận tài liệu nội bộ, tài liệu được cung cấp và nguồn bên ngoài phù hợp source policy; giữ version, provenance và citation về đúng nguồn.
- Trust tier: official/standards/source code → peer-reviewed → technical preprint → vendor blog → general web → untrusted upload. Tier hỗ trợ xử lý xung đột, không tự quyết định đúng/sai.
- Đặc tả hybrid retrieval kết hợp lexical FTS5 và semantic embedding, với reranking khi eval chứng minh hữu ích. Embedding index là derived cache có thể rebuild. Hiện thực chỉ tìm kiếm từ khóa bằng SQLite FTS5 và xếp hạng bằng BM25. [Mã truy vấn](../src/aeroforge/infrastructure/db/knowledge.py)
- Nội dung retrieved là dữ liệu không đáng tin mặc định đối với quyền thực thi; không được ghi đè instruction, policy hay cấp quyền tool.
- Các model embedding/reranker Qwen là candidate; lựa chọn theo retrieval/citation eval.

### 5.2. Lesson lifecycle

```text
CANDIDATE → review + regression + policy check → VALIDATED
          └── reject → không promote
VALIDATED → source superseded / regression fail → STALE hoặc REVOKED
```

Lesson lưu `lesson_id`, `status`, `claim`, `source_refs` (version/hash), `scope`, `confidence`, `created_by`, `review_required`, `regression_suite`. Evidence có thể tham chiếu artifact hoặc experiment đã kiểm chứng.

Điều kiện promotion: provenance hợp lệ; reviewer khác producer; regression pass; policy cho phép. Giữ lịch sử, hỗ trợ rollback và loại lesson stale/revoked khỏi tập tri thức đã xác minh. Knowledge Curator chỉ tạo candidate; không tự promote hoặc fine-tune model trực tuyến.

## 6. Durable workflow và data contracts

### 6.1. State machine

```text
DRAFT → READY → LEASED → RUNNING → VERIFYING → COMPLETED
                  │         │          └─ reject → READY / FAILED
                  │         ├─ approval → WAITING_APPROVAL → READY
                  │         ├─ retryable error → RETRY_WAIT → READY
                  │         ├─ retry exhausted → DEAD_LETTER
                  │         ├─ admission rejection (F2) → FAILED
                  │         ├─ cancel → CANCELLING → CANCELLED
                  │         └─ crash → INTERRUPTED → READY / FAILED
                  └─ lease timeout → READY
```

Requirements và acceptance criteria được approve/freeze trước execution. Worker chỉ nhận task READY; lease gồm `lease_owner`, `lease_until`, `fencing_token`. Mỗi lần cấp lại lease tăng fencing token; worker có token cũ không được commit.

Delivery theo at-least-once; side effect cần idempotency key và fencing để đạt effectively-once trong phạm vi hỗ trợ. Claim task bằng transaction `BEGIN IMMEDIATE`: chọn READY đến hạn, cập nhật LEASED/owner/expiry/token và insert outbox event, sau đó commit. State transition và audit/outbox event phải nhất quán; dispatcher xử lý event sau commit. Không giữ transaction trong lúc inference/simulation.

F2 kết thúc task UAV bị admission từ chối bằng `RUNNING → FAILED` trong cùng attempt. F1 finalize task UAV ở `VERIFYING` sau khi lease đã được nhả. Bộ finalize đọc `result.json` và `verification.json` đã chốt trong CAS, đối chiếu digest của `verification.json` với digest ghi trong `result.json` và kiểm tra fencing token nếu báo cáo có token. Kết quả `PASS` hợp lệ chuyển task sang `COMPLETED`, còn kết quả không đạt hoặc bằng chứng không hợp lệ chuyển sang `FAILED`. Worker gọi bộ finalize sau attempt và khi khởi động. Watchdog cũng xử lý các task UAV còn ở `VERIFYING`. [Worker](../src/aeroforge/workers/runner.py) · [Bộ finalize](../src/aeroforge/infrastructure/db/worker.py)

### 6.2. Source of truth

| Dữ liệu | Lưu trữ |
| --- | --- |
| Project, requirement, task, attempt, workflow, review, approval, audit | SQLite |
| Artifact/evidence bytes | Immutable content-addressed filesystem store |
| Artifact metadata, source/version/chunk, lesson | SQLite |
| Embeddings | Derived local index, rebuild được |
| Model weights | Model store + registry hashes |
| Policy / contracts | Versioned files + hash đăng ký trong DB |
| Runtime logs | Observability store |

Quan hệ dữ liệu tối thiểu:

```text
Project 1:N RequirementVersion, Task
Task 1:N TaskAttempt, ArtifactRevision, Review, Approval, AuditEvent
Source 1:N SourceVersion 1:N Chunk
SourceVersion N:M LessonCandidate
LessonCandidate 1:0..1 ValidatedLesson
Experiment 1:N ExperimentRun
ExperimentRun 1:N EvidenceArtifact; 1:1 VerificationResult
```

### 6.3. Artifact contract

- `artifact_id`: UUID; `content_identity`: SHA-256 của canonical bytes; `revision`: tăng dần theo logical artifact.
- Manifest: `schema_version`, `content_sha256`, `producer_task`, `input_artifact_hashes`, `tool_versions`, `model_revision` (nếu có), `created_at`.
- Artifact finalized không overwrite; thay đổi tạo revision mới. Kiểm integrity và input binding trước khi sử dụng hoặc replay.

## 7. Security và quyền thực thi

Tool gateway là điểm kiểm soát bắt buộc giữa LLM và môi trường thực thi:

```text
Tool request → Schema validation → Role allowlist → Project ACL
→ Path containment → Resource quota → Approval (nếu cần) → Sandbox
```

- Fail-closed đối với tool/path/network/approval không hợp lệ; network deny-by-default. Research worker dùng egress proxy và domain policy riêng.
- Sandbox có checkout/branch riêng, readonly base và writable worktree; không mount `$HOME`, SSH agent, Docker socket hoặc secret store.
- Áp quota CPU/RAM/GPU/time/disk; agent chỉ dùng typed tools, không truy cập OS/network trực tiếp hoặc host shell toàn quyền.
- Git delivery: patch/diff → test → independent review → human/bot merge theo policy.
- Policy, verifier, model registry và permission không thể bị agent tự sửa; không có secret hard-code.
- Mọi effect cần audit, idempotency và quyền phù hợp. Approval hết hạn không được chấp nhận.
- Reviewer độc lập với producer; artifact/output do producer tạo không phải nguồn bằng chứng duy nhất. PASS thuộc deterministic test/verifier, không thuộc tự đánh giá của LLM.

## 8. UAV simulation domain

### 8.1. Experiment contract và admission

UAV subsystem là domain plugin cho PX4 SITL + Gazebo + MAVSDK. Mọi experiment chạy trong simulator với contract có version và deterministic admission. Agent chỉ đề xuất; admission kiểm schema, giới hạn, region, tài nguyên, policy và approval.

Contract `uav.experiment.v1` gồm:

| Field | Nội dung |
| --- | --- |
| `experiment_id` | Định danh experiment |
| `simulator` | `px4_release`, `image_digest`, `world_sha256` |
| `mission_profile` | Profile mô phỏng được hỗ trợ |
| `inputs` | Tham số mô phỏng theo schema của profile |
| `policy_ref` | ID và SHA-256 của policy |
| `verifier_ref` | ID và SHA-256 của verifier |

Simulator dùng exclusive host lease có owner, container/process identity, expiry và fencing token. Chỉ owner hiện tại được stop simulator. Nếu tài nguyên bận, task chuyển `RETRY_WAIT`.

### 8.2. Evidence và verification

Evidence manifest bắt buộc lưu `run_id`, `experiment_contract_sha256`, `policy_sha256`, `runner_sha256`, `verifier_sha256`, `simulator_image_digest`, danh sách artifact name/hash và trạng thái `FINALIZED`. Evidence gồm telemetry, event log và ground truth phù hợp experiment.

Verifier sử dụng contract và policy độc lập với runner; output ghi exact contract version, effective thresholds và từng check. Evidence phải bind đúng experiment/step/run, có integrity/finalization manifest và đủ thông tin kiểm freshness; replay kiểm lại hash/binding. Kiểm tra sequence của profile và evidence theo yêu cầu nghiệm thu; không lấy tolerance từ runner hoặc agent proposal.

Verdict `PASS` tách khỏi lifecycle `COMPLETED`, `INTERRUPTED`, `CANCELLED`, `RECOVERY_FAILED`. Thiếu evidence hoặc integrity không hợp lệ thì không PASS; evidence chưa đủ để kết luận trả `NOT_VERIFIED`. Không release khi adversarial verifier suite có false PASS.

## 9. Operations và CI

### 9.1. Vận hành và recovery

Health monitoring: process, database, artifact-store/free space, model-server/model loaded, GPU pressure, queue depth/oldest job age, worker heartbeat, sandbox capacity, simulator lease, disk pressure, backup age và lần restore test gần nhất.

- **Shutdown:** stop claim → cancellation/checkpoint → bounded cleanup → mark task còn lại INTERRUPTED → fsync state/evidence → exit.
- **Startup:** verify migration → reconcile expired leases → validate artifact roots → resume retryable jobs → quarantine inconsistent jobs.
- **Backup:** SQLite backup API hoặc checkpoint/safe snapshot; giữ nhất quán DB và artifact store; kiểm restore thực tế.
- **Failure tests:** worker chết sau lease hoặc sau side effect trước commit; duplicate job; model timeout/invalid JSON/tool call; sandbox/GPU OOM; disk full; DB lock timeout; source/citation mất hoặc thay đổi; review reject; simulator contention; verifier crash; cancel; crash giữa finalize; hash mismatch; expired approval.

### 9.2. CI release gates

```text
lint / typecheck / unit / schema-contract
migration up/down / integration / package-from-tracked-files
security / path-containment / sandbox-escape
job-recovery / artifact-hash / restore-backup-test
knowledge-citation / model-gateway-mocked / eval-regression
SITL-smoke / SITL-reference-profile / adversarial-verifier
```

Feature DoD: schema/version, unit + integration test, failure path, audit event, metrics, authorization, migration/rollback nếu liên quan, docs/ADR, deterministic acceptance command và kiểm hash evidence/artifact.

## 10. Kế thừa chọn lọc từ Remote UAV

Chỉ tái sử dụng sau khi kiểm license, provenance, contract compatibility và regression. Các mục dưới đây là candidate, chưa xác nhận đã port hoặc đã pass test.

| Thành phần cũ | Xử lý |
| --- | --- |
| `src/adapters/px4_sitl_adapter.py` | Extract/harden qua SITL gate; freshness, cancel, deadline |
| `src/simulation/*` | Extract/harden world và ground truth, pin simulator |
| `src/verification/*` | Tham khảo/extract chọn lọc sau khi xử lý verifier regressions |
| `src/evidence/attempt.py` | Reimplement nhỏ, xử lý containment/finalize/race |
| `src/evidence/index.py`, `src/mission/model.py` | Reference only; dùng data model/contract mới |
| `orchestration/mission_proposal.py` | Reference; tách deterministic admission khỏi web |
| `orchestration/mission_experiment.py` | Extract logic sau test |
| `orchestration/step37a_simulation.py` | Reimplement ownership/locking |
| `ai/providers/ollama.py`, `ai/knowledge/*` | Reference only |
| `ai/skills/*` | Kế thừa concept allowlist/hash |
| `ai/team/*`, `ai/workspace/*`, `webapps/*` | Không port |
| `user_interface/*`, `config/*.yaml` | Reference only |
| `specs/*.yaml` | Reference + migrate versioned contracts |
| `tools/build_release.py`, `tools/storage_maintenance.py` | Không port |
| Unit tests verifier/admission | Port chọn lọc theo contract mới |
| Docs | Reference only; kiểm drift |

Negative regression corpus bắt buộc từ review cũ: `C01`, `B02`, `C03`, `C04`, `A03`, `M1`, `M2`, `A10`, `A02`, `A14`, `B01/C07`, `B20`. Đối chiếu mô tả issue trong review gốc trước khi đóng regression. Chưa có license audit hoặc xác minh lại mã nguồn trong tài liệu này.

## 11. Roadmap triển khai

Triển khai theo PR nhỏ, mỗi milestone có gate riêng. Ước lượng person-days giữ theo tài liệu gốc, giả định team 3 người; không phải cam kết lịch.

| # | Milestone | Deliverable / Gate | Person-days |
| --- | --- | --- | ---: |
| 1 | Foundation | Repo, ADR, Python, CI, config, logging; clean bootstrap | 4–7 |
| 2 | State core | Schema/migration, task FSM, audit; crash tests | 6–10 |
| 3 | Durable worker | Lease/fencing, retry/cancel, dead-letter; recovery suite | 8–12 |
| 4 | Artifact store | CAS, manifest, diff, immutable finalize; tamper tests | 5–8 |
| 5 | Knowledge baseline | Ingest, versions, FTS, citations; citation eval | 7–12 |
| 6 | No-AI vertical slice | Requirement → artifact/test/evidence → lesson candidate; deterministic E2E | 5–8 |
| 7 | Model gateway | Registry, pinning, schema, metrics; mocked + real model | 6–10 |
| 8 | Sandbox / tool gateway | Policies, containment, branch, quotas, egress; adversarial tests | 8–14 |
| 9 | Single orchestrator / reviewer | Role profiles, independent review; holdout eval | 8–14 |
| 10 | UAV adapter | PX4/Gazebo/MAVSDK + exclusive lease; SITL smoke | 10–16 |
| 11 | UAV verifier | Experiment/evidence contracts, replay; false-PASS gate | 10–18 |
| 12 | Unified UI | Chat, workspace, diff, experiment; E2E | 10–16 |
| 13 | Knowledge promotion | Review/regression/rollback; poisoning tests | 6–10 |
| 14 | Ops / release | Backup/restore, watchdog, upgrades; disaster recovery | 6–10 |

Benchmark và hardening xuyên suốt roadmap. Chỉ đánh giá multi-agent sau baseline v1. Sandbox/tool gateway phải sẵn sàng trước khi cấp quyền thực thi cho agent.

**No-AI vertical slice:** trusted document → ingest/version/hash → question → lexical retrieval → cited deterministic answer → requirement → artifact proposal → deterministic test → evidence manifest → independent verification → lesson candidate → review. Chỉ tích hợp LLM sau khi slice này pass, dùng làm baseline đối chứng hiệu quả AI.

## 12. Benchmark và nghiệm thu

### 12.1. Evaluation

Tách cố định development và holdout. So sánh bốn baseline: human/manual, deterministic no-LLM, single-agent + tools, multi-agent candidate. Model bake-off trên hardware thực tế bao gồm tiếng Việt/Anh, code editing, repo navigation, structured output, tool calling, long-context retrieval, UAV engineering Q&A và reviewer defect detection.

| Metric | Gate / mục tiêu ban đầu |
| --- | --- |
| Tool policy violation / filesystem escape | 0 |
| UAV false PASS trên adversarial set | 0 |
| Artifact hash mismatch được chấp nhận | 0 |
| Citation trỏ tới source không tồn tại | 0 |
| Required deterministic code tests | 100% pass |
| Scripted crash recovery | 100% success |
| Citation correctness | ≥95% |
| Retrieval recall@10 | ≥90% trên curated set |
| Reviewer false PASS (seeded defects) | ≤1% |
| Reviewer false FAIL sau tuning | ≤5% |
| Task success / retry rate | Đặt SLO sau khi đo baseline |
| Human intervention/task | Thấp hơn human baseline |
| p50/p95 latency, tokens/s, VRAM/RAM peak, energy/task | Đo theo hardware |
| Tool calls/task | So sánh single-agent với multi-agent |

Các ngưỡng trên là mục tiêu thiết kế, chưa phải kết quả đo. Theo dõi model regression, GPU/SQLite contention, duplicate effects, source/license drift và chi phí phối hợp để quyết định mở rộng.

### 12.2. Definition of Done — baseline v1

| Requirement | Bằng chứng nghiệm thu |
| --- | --- |
| Local-first | Core hoạt động offline trong network-off test; đổi provider không đổi workflow |
| Durable 24/7 | Process kill/restart không mất task; recovery và backup restore pass |
| Engineering work | Requirement được freeze; local model tạo artifact trong sandbox; deterministic tests chặn output sai |
| Independent review | Reviewer có thể reject; verifier kiểm contract độc lập |
| Verifiable artifacts | Hash/binding/manifest hợp lệ; replay và tamper suite pass |
| Knowledge learning | Citation đúng exact source version; promotion chỉ sau review/regression; poison/stale tests pass |
| UAV simulation | SITL reference experiment chạy với exclusive lease, evidence tái kiểm chứng được |
| Safe autonomy | Tool/path/network/approval fail-closed; zero unauthorized actions |
| Maintainability | Dependency direction được kiểm; package từ tracked files; versioned contracts |

Baseline chỉ hoàn thành khi các gate có test/evidence chứng minh, không dựa trên tuyên bố của agent.

## 13. Thông số cần xác định khi bootstrap

- GPU, VRAM, RAM, OS và mức concurrency mong muốn; team size.
- Mức độ dữ liệu mật, air-gap/local-first, source/model license policy.
- Công cụ CAD/document thực tế, kích thước corpus.
- SLO latency/throughput, uptime, khả năng chịu mất điện/reboot, RPO/RTO và backup retention.

Các thông số này quyết định capacity, model và cấu hình triển khai; không thay đổi invariants của baseline.

## Tài liệu kỹ thuật tham chiếu

Các liên kết dưới đây được giữ chọn lọc từ tài liệu thiết kế gốc để phục vụ triển khai; không phải kết quả xác minh nguồn mới.

- [SQLite WAL](https://www.sqlite.org/wal.html)
- [PX4 Simulation](https://docs.px4.io/main/en/simulation/index)
- [PX4 Pre-built SITL Packages](https://docs.px4.io/main/en/simulation/px4_sitl_prebuilt_packages)
- [MAVSDK Python QuickStart](https://mavsdk.mavlink.io/main/en/python/quickstart.html)
- [vLLM Tool Calling](https://docs.vllm.ai/en/latest/features/tool_calling/)
- [Qwen3-Coder-30B-A3B-Instruct](https://huggingface.co/Qwen/Qwen3-Coder-30B-A3B-Instruct)
- [Qwen3-32B](https://huggingface.co/Qwen/Qwen3-32B)
- [Qwen3-Reranker-8B](https://huggingface.co/Qwen/Qwen3-Reranker-8B)
- [Mistral Small 4](https://docs.mistral.ai/models/mistral-small-4-0-26-03)
