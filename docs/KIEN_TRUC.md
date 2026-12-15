# Kiến trúc AeroForge

Ảnh chụp mã nguồn tại `e5dac4e` (08/12/2026). AeroForge là modular monolith Python 3.12, với worker và các tiến trình thực thi được cô lập. Phạm vi UAV chỉ gồm mô phỏng. [ADR-002](../ADR/ADR-002.md) · [ADR-010](../ADR/ADR-010.md) · [pyproject.toml](../pyproject.toml)


Bản mô tả chi tiết hệ thống hiện tại, đầu vào và đầu ra: [KIEN_TRUC_CHI_TIET.md](KIEN_TRUC_CHI_TIET.md).

## Ảnh tổng quan

![Kiến trúc dự án](images/01-kien-truc-du-an.png)
![Kiến trúc hệ thống](images/02-kien-truc-he-thong.png)
![Task FSM](images/03-task-fsm.png)
![Kiến trúc AI Agent](images/04-kien-truc-ai-agent.png)
![Timeline](images/05-timeline.png)

Nguồn HTML của ảnh: `docs/images/src/` (render 1920x1080 bằng Chrome headless).

## 1. Kiến trúc dự án (code)

Mũi tên liền là hướng import giữa các package, mũi tên đứt chỉ lời gọi HTTP hoặc luồng cấu hình từ JSON tới nơi sử dụng. Bảng dưới sơ đồ dẫn tới mã nguồn của từng khối.

```mermaid
flowchart TB
    subgraph Entry["Giao diện và tiến trình"]
        UI["ui"] -.->|HTTP| API["api"]
        W["workers"]
        O["ops"]
    end
    subgraph Core["Nghiệp vụ và kiểm chứng"]
        A["application"] --> D["domain"]
        A --> V["verification"]
        V -->|admission| A
        V --> D
    end
    subgraph Adapters["Adapter và tiến trình mô phỏng"]
        I["infrastructure"]
        R["uav_runner"]
    end
    subgraph Inputs["Đầu vào theo phiên bản"]
        C["contracts/"]
        P["policies/"]
    end
    API --> A & D & I & O
    W --> A & D & I & O & R
    O --> A & I
    I --> A & D
    R --> A & D
    C -.-> A
    P -.-> A & V
```

| Khối | Module chính và trách nhiệm |
| --- | --- |
| `domain` | FSM và lease trong [task.py](../src/aeroforge/domain/task.py), kiểu dữ liệu [uav.py](../src/aeroforge/domain/uav.py), [artifact.py](../src/aeroforge/domain/artifact.py), [knowledge.py](../src/aeroforge/domain/knowledge.py), [model.py](../src/aeroforge/domain/model.py), [tools.py](../src/aeroforge/domain/tools.py). |
| `application` | Use case và điều phối trong [orchestrator.py](../src/aeroforge/application/orchestrator.py), [tasks.py](../src/aeroforge/application/tasks.py), [control_plane.py](../src/aeroforge/application/control_plane.py), [uav_pipeline.py](../src/aeroforge/application/uav_pipeline.py), [model_gateway.py](../src/aeroforge/application/model_gateway.py), [tool_gateway.py](../src/aeroforge/application/tool_gateway.py) và [lessons.py](../src/aeroforge/application/lessons.py). |
| `infrastructure` | Repository và migration [db/](../src/aeroforge/infrastructure/db/), [CAS](../src/aeroforge/infrastructure/artifacts/cas.py), adapter [Ollama](../src/aeroforge/infrastructure/model_gateway/ollama.py), [sandbox](../src/aeroforge/infrastructure/sandbox/) và [SSH](../src/aeroforge/infrastructure/ssh_remote_executor.py). |
| `workers` | Vòng lặp claim/heartbeat/cancel trong [runner.py](../src/aeroforge/workers/runner.py), handler UAV qua SSH trong [uav_experiments.py](../src/aeroforge/workers/uav_experiments.py), adapter chạy SITL nội bộ trong [uav.py](../src/aeroforge/workers/uav.py). |
| `api` | HTTP server, xác thực, định tuyến và phục vụ SPA trong [server.py](../src/aeroforge/api/server.py), CLI trong [__main__.py](../src/aeroforge/api/__main__.py). |
| `verification` | Verifier UAV và replay trong [uav_verifier.py](../src/aeroforge/verification/uav_verifier.py) và [__main__.py](../src/aeroforge/verification/__main__.py), property engine trong [properties.py](../src/aeroforge/verification/properties.py). |
| `uav_runner` | Chạy Docker/PX4 SITL, điều phối bay qua MAVSDK và ghi bằng chứng trong [docker.py](../src/aeroforge/uav_runner/docker.py), [runner.py](../src/aeroforge/uav_runner/runner.py), [flight.py](../src/aeroforge/uav_runner/flight.py), [evidence.py](../src/aeroforge/uav_runner/evidence.py). |
| `ops` | [Init](../src/aeroforge/ops/__main__.py), [lifecycle](../src/aeroforge/ops/lifecycle.py), [health/watchdog](../src/aeroforge/ops/health.py), [backup/restore](../src/aeroforge/ops/backup.py), [retention](../src/aeroforge/ops/retention.py). |
| `ui` | SPA JavaScript thuần đọc task, artifact và dữ liệu UAV qua API. [ui/dist/](../ui/dist/) |
| `contracts/`, `policies/` | JSON được quản lý trong Git: [schema model và registry](../contracts/model/), [role profiles](../contracts/roles/), [experiment.v1](../contracts/uav/experiment.v1.json) và các policy v1 cho [tool](../policies/tools.v1.json), [knowledge](../policies/knowledge.v1.json), [admission UAV](../policies/uav.v1.json), [verifier UAV](../policies/uav_verifier.v1.json). |

[.importlinter](../.importlinter) cấm `domain → application/infrastructure/api/workers`, `application → infrastructure/api` và `verification → uav_runner`. Đây là ba hợp đồng `forbidden`. Hướng `application ↔ verification` ở cấp package có thật: pipeline gọi verifier, verifier gọi admission của application. Các entry point CLI ở gốc package lắp ghép adapter, ví dụ [code.py](../src/aeroforge/code.py) và [uav.py](../src/aeroforge/uav.py).

## 2. Kiến trúc hệ thống (deployment/runtime)

| Khối | Bố trí và điểm vào |
| --- | --- |
| Laptop | Dev và CI với `scripts/ci.sh` chạy Ruff, mypy, import-linter và pytest. Có thể gọi Ollama trên GPU server qua SSH tunnel và `AEROFORGE_OLLAMA_URL`. [ci.sh](../scripts/ci.sh) · [ADR-013](../ADR/ADR-013-local-model-capacity.md) |
| `aeroforge-server` | `/opt/aeroforge/{app,venv,data}`. User service `aeroforge-worker.service` khởi động lại khi lỗi. `aeroforge-watchdog.timer` gọi oneshot mỗi phút để kiểm tra health, thu hồi lease và xử lý task UAV còn ở `VERIFYING`. Cả hai service đọc `~/.config/aeroforge/worker.env`. [STATUS.md](../STATUS.md) · [systemd units](../deploy/systemd/) · [health.py](../src/aeroforge/ops/health.py) |
| API / SPA | `python -m aeroforge.api serve --data-dir /opt/aeroforge/data` là tiến trình riêng, mặc định bind `127.0.0.1:8780`. SPA phục vụ cùng origin từ `ui/dist/` với CSP `default-src 'self'`. API yêu cầu Bearer token ngoại trừ `GET /api/health`. Bộ unit trong repo gồm worker và watchdog. [API.md](API.md) · [server.py](../src/aeroforge/api/server.py) · [deploy/systemd/](../deploy/systemd/) |
| SQLite / CAS | `aeroforge.ops init` khởi tạo và migrate. API, worker và watchdog dùng chung `state.sqlite3` (WAL, `synchronous=FULL`) và CAS `data/cas/sha256/`. SQLite giữ state, queue, audit, outbox và metadata revision. CAS giữ nội dung theo SHA-256. [ops/__main__.py](../src/aeroforge/ops/__main__.py) · [db/__init__.py](../src/aeroforge/infrastructure/db/__init__.py) · [cas.py](../src/aeroforge/infrastructure/artifacts/cas.py) |
| Ollama | Model trên GPU server. Provider mặc định kết nối `127.0.0.1:11434` và kiểm tra digest theo registry. [ollama.py](../src/aeroforge/infrastructure/model_gateway/ollama.py) · [registry.json](../contracts/model/registry.json) |
| SSH / SITL | Trên server dùng `AEROFORGE_SIM_HOST=aeroforge-sim` theo bố trí loopback ghi trong STATUS. Mặc định trong mã là `aeroforge-server`. SSH/SCP trao đổi contract và bằng chứng qua `/opt/aeroforge/runtime/`. Runner khóa độc quyền trên host và chọn image cục bộ `px4io/px4-sitl-gazebo@sha256:29a5a1b5af77e5d39b67bc6664d36acead63f9dfb829475216522b1feec8036e` theo digest. [STATUS.md](../STATUS.md) · [ssh_remote_executor.py](../src/aeroforge/infrastructure/ssh_remote_executor.py) · [docker.py](../src/aeroforge/uav_runner/docker.py) · [uav.v1.json](../policies/uav.v1.json) · [SBOM](sbom/px4-sitl-gazebo.dpkg.tsv) |

### Một thử nghiệm UAV qua service worker

```mermaid
sequenceDiagram
    participant UI as SPA
    participant API as HTTP API
    participant S as SQLite và CAS
    participant W as Worker và UAV pipeline
    participant M as Model Gateway / Ollama
    participant R as SSH / PX4 SITL
    participant V as Independent verifier
    UI->>API: POST /api/experiments với goal và profile
    API->>S: Ghi yêu cầu frozen vào CAS, enqueue READY
    API-->>UI: 202 và task_id
    W->>S: Claim READY, tăng fencing token, LEASED rồi RUNNING
    W->>M: Yêu cầu UavExperimentProposal.v1 (không cấp tool)
    M-->>W: Dữ liệu đầu vào đề xuất
    W->>W: Tạo contract từ policy và kiểm tra admission
    alt REJECTED
        W->>S: Finalize result.json, RUNNING → FAILED (F2)
    else ADMITTED
        W->>S: Finalize contract.json và cấp simulator lease có token
        W->>R: SCP contract, SSH chạy runner với run_id và token
        Note over S,R: Heartbeat gia hạn task lease và simulator lease khi thực thi
        R->>R: Admission lại, bay SITL, ghi và finalize bằng chứng
        R-->>W: SCP telemetry, events, ground truth và manifest
        W->>S: Nhả simulator lease, finalize evidence và đọc lại từ CAS
        W->>V: Kiểm tra contract và bằng chứng đã đọc từ CAS
        V-->>W: verification.json với PASS / FAIL / NOT_VERIFIED
        W->>S: Finalize verification.json và result.json
        W->>S: RUNNING → VERIFYING, nhả task lease
        W->>S: Finalizer kiểm digest và token rồi ghi COMPLETED hoặc FAILED
    end
    UI->>API: GET /api/experiments/{task_id}
    API->>S: Đọc state, verdict và telemetry
```

Khối worker/pipeline gồm [runner.py](../src/aeroforge/workers/runner.py), [uav_experiments.py](../src/aeroforge/workers/uav_experiments.py), [uav_pipeline.py](../src/aeroforge/application/uav_pipeline.py) và [uav_admission.py](../src/aeroforge/application/uav_admission.py). SQLite kiểm fencing ở [db/worker.py](../src/aeroforge/infrastructure/db/worker.py) và [db/sim_leases.py](../src/aeroforge/infrastructure/db/sim_leases.py). Khối verifier đọc contract, policy và bằng chứng gồm `telemetry.jsonl`, `events.jsonl`, `ground_truth.json` và `manifest.json`. [control_plane.py](../src/aeroforge/application/control_plane.py) · [contracts/uav/experiment.v1.json](../contracts/uav/experiment.v1.json) · [evidence.py](../src/aeroforge/uav_runner/evidence.py) · [uav_verifier.py](../src/aeroforge/verification/uav_verifier.py)

F1 đối chiếu digest của `verification.json` với `result.json` và đối chiếu task fencing token khi báo cáo có trường này. Báo cáo cũ vẫn phải khớp digest. Chỉ `PASS` hợp lệ mới đưa task tới `COMPLETED`. Startup và watchdog chạy lại bước finalizer nếu worker dừng giữa hai lần chuyển state. Các lỗi như simulator bận hoặc lỗi model/provider có thể đi qua retry. [uav_finalization.py](../src/aeroforge/application/uav_finalization.py) · [db/worker.py](../src/aeroforge/infrastructure/db/worker.py) · [lifecycle.py](../src/aeroforge/ops/lifecycle.py) · [health.py](../src/aeroforge/ops/health.py)

### Task FSM

Mọi cạnh dưới đây lấy từ `ALLOWED_TRANSITIONS`. `COMPLETED`, `FAILED`, `DEAD_LETTER` và `CANCELLED` là trạng thái cuối. [domain/task.py](../src/aeroforge/domain/task.py)

```mermaid
stateDiagram-v2
    DRAFT --> READY
    READY --> LEASED
    LEASED --> RUNNING
    LEASED --> READY
    RUNNING --> VERIFYING
    RUNNING --> FAILED
    RUNNING --> WAITING_APPROVAL
    RUNNING --> RETRY_WAIT
    RUNNING --> DEAD_LETTER
    RUNNING --> CANCELLING
    RUNNING --> INTERRUPTED
    VERIFYING --> COMPLETED
    VERIFYING --> READY
    VERIFYING --> FAILED
    WAITING_APPROVAL --> READY
    RETRY_WAIT --> READY
    CANCELLING --> CANCELLED
    INTERRUPTED --> READY
    INTERRUPTED --> FAILED
```

## 3. Kiến trúc hệ thống AI Agent

Một orchestrator điều phối `code_change` qua các task `planner`, `code`, `reviewer`. Pipeline UAV gọi model trực tiếp với profile `uav_experiment`. Bảy role profile định nghĩa prompt, phạm vi context, schema đầu ra và quyền tool. [orchestrator.py](../src/aeroforge/application/orchestrator.py) · [uav_pipeline.py](../src/aeroforge/application/uav_pipeline.py) · [role_profiles.py](../src/aeroforge/application/role_profiles.py)

### Role profiles và model gateway

Tất cả role có budget **24.000 input tokens, 4.096 output tokens, tối đa 6 model calls**. Cột tool là allowlist cấp model. `RoleRunner` thực thi giới hạn số lượt trong vòng lặp, còn pipeline UAV gọi gateway một lần với repair tắt. [role_runner.py](../src/aeroforge/application/role_runner.py) · [uav_pipeline.py](../src/aeroforge/application/uav_pipeline.py)

| Role | Allowlist | Deadline | Tool calls tối đa | Schema |
| --- | --- | ---: | ---: | --- |
| [planner](../contracts/roles/planner.json) | `repo.read`, `repo.list`, `knowledge.search`, `artifact.read` | 180 s | 8 | `Plan.v1` |
| [research](../contracts/roles/research.json) | `knowledge.search` | 180 s | 8 | `ResearchClaims.v1` |
| [design](../contracts/roles/design.json) | `artifact.read` | 180 s | 8 | `DesignArtifact.v1` |
| [code](../contracts/roles/code.json) | `repo.read`, `repo.list` | 180 s | 8 | `PatchProposal.v2` |
| [reviewer](../contracts/roles/reviewer.json) | `repo.read`, `repo.list` | 600 s | 8 | `ReviewVerdict.v1` |
| [knowledge_curator](../contracts/roles/knowledge_curator.json) | `repo.read`, `repo.list`, `knowledge.search`, `artifact.read` | 180 s | 8 | `LessonCandidate.v1` |
| [uav_experiment](../contracts/roles/uav_experiment.json) | Rỗng | 180 s | 0 | `UavExperimentProposal.v1` |

- **Gán model hiện tại.** Producer `code_change` mặc định là `coder_primary` (`qwen3.5:latest`, digest `6488c96f…`). SPA chọn sẵn profile này cho UAV, soak cũng mặc định dùng nó. API yêu cầu caller gửi `profile`, còn CLI UAV yêu cầu `--profile`. Reviewer mặc định `reviewer_qwen35_think` dùng cùng digest với `thinking=true`. Registry giữ `coder_qwen3_30b` (`qwen3-coder:30b`, `06c1097e…`) và `reviewer_qwen35` (thinking tắt) làm tùy chọn. [registry.json](../contracts/model/registry.json) · [code.py](../src/aeroforge/code.py) · [ui/dist/app.js](../ui/dist/app.js) · [soak.py](../scripts/soak.py) · [server.py](../src/aeroforge/api/server.py) · [uav.py](../src/aeroforge/uav.py)
- **Gateway.** Registry ghim digest và context cap. Gateway kiểm token budget, deadline và revision, xác thực output theo JSON schema. Gateway có thể yêu cầu sửa JSON một lần theo mặc định. `RoleRunner` tắt repair của gateway và tự phản hồi lỗi trong giới hạn role. Fallback chỉ áp dụng cho timeout/lỗi provider khi profile khai báo fallback. Registry hiện đặt toàn bộ `fallback` thành `null`. Trace SQLite ghi request hash, registry hash, revision, latency, usage và outcome theo lượt gọi. [model_registry.py](../src/aeroforge/application/model_registry.py) · [model_gateway.py](../src/aeroforge/application/model_gateway.py) · [role_runner.py](../src/aeroforge/application/role_runner.py) · [model_traces.py](../src/aeroforge/infrastructure/db/model_traces.py)

### Tool gateway và ranh giới tin cậy

```mermaid
flowchart LR
    subgraph Data["Dữ liệu không tin cậy"]
        L["Model output / tool request"]
    end
    subgraph GW["ToolGateway và policy v1"]
        S["Schema"] --> R["Role allowlist"] --> A["Project ACL"] --> P["Path containment"]
        P --> Q["Quota và idempotency"] --> H["Approval nếu cần"]
    end
    subgraph Isolated["Thực thi cô lập"]
        B["Worktree: bwrap trong systemd-run scope"]
    end
    L --> S
    H --> B
```

`RoleRunner` lấy giao của allowlist trong role profile và policy. Gateway kiểm ACL dự án rồi chuẩn bị đường dẫn trong worktree trước khi kiểm quota và approval. Approval gắn với digest của request/policy và có hạn dùng. Gateway dự trữ bản ghi audit trước khi chạy effect. Sandbox dùng namespace tách mạng, worktree và cgroup limits. Nội dung truy xuất, tool output và model output được xử lý như dữ liệu. Controller có quyền riêng qua policy để gọi `repo.write_files` và `test.run`. [role_runner.py](../src/aeroforge/application/role_runner.py) · [tool_gateway.py](../src/aeroforge/application/tool_gateway.py) · [tools.v1.json](../policies/tools.v1.json) · [db/tools.py](../src/aeroforge/infrastructure/db/tools.py) · [worktree.py](../src/aeroforge/infrastructure/sandbox/worktree.py) · [bwrap.py](../src/aeroforge/infrastructure/sandbox/bwrap.py)

### Knowledge, RAG và lessons

- Ingest lưu `SourceVersion`, provenance và hash nội dung, chia chunk và tìm từ khóa bằng SQLite FTS5/BM25. Citation ghim version, chunk, hash, khoảng ký tự và trích đoạn. `resolve_citation` đối chiếu với đúng bytes nguồn trong CAS. Vertical slice no-AI dùng retrieval này để tạo câu trả lời có citation. CLI `code_change` để trống callback retrieval của orchestrator. Tool `knowledge.search` trong sandbox tìm chuỗi trong thư mục `knowledge/` của worktree. [worktree.py](../src/aeroforge/infrastructure/sandbox/worktree.py) · [knowledge.py](../src/aeroforge/application/knowledge.py) · [db/knowledge.py](../src/aeroforge/infrastructure/db/knowledge.py) · [004_knowledge.sql](../src/aeroforge/infrastructure/db/migrations/004_knowledge.sql) · [slice.py](../src/aeroforge/application/slice.py) · [orchestrator.py](../src/aeroforge/application/orchestrator.py) · [code.py](../src/aeroforge/code.py)
- Lesson bắt đầu ở `CANDIDATE`. Reviewer độc lập xác nhận provenance, regression và policy để chuyển sang `VALIDATED`, hoặc bác bỏ thành `REJECTED`. Nguồn được thay phiên bản đưa lesson đã xác thực sang `STALE`. Regression hỏng hoặc thu hồi thủ công đưa lesson sang `REVOKED`. Rollback ghi sự kiện và kiểm lại điều kiện khi khôi phục `VALIDATED`. `verified_knowledge` chỉ tìm lesson `VALIDATED`. [lessons.py](../src/aeroforge/application/lessons.py) · [009_lessons.sql](../src/aeroforge/infrastructure/db/migrations/009_lessons.sql) · [knowledge.v1.json](../policies/knowledge.v1.json)

### Gate của `code_change`

```mermaid
flowchart LR
    subgraph Agent["Các lượt gọi model"]
        P["Planner"]
        C["Producer: PatchProposal.v2"]
        R["Reviewer với context mới"]
    end
    subgraph Controller["Controller và sandbox"]
        F["Frozen requirement và base commit"]
        D["Áp full-file edits, tạo diff"]
        T["Required tests trong worktree chỉ đọc"]
        G{"Tests pass và APPROVE?"}
    end
    F --> P --> C --> D --> T --> R --> G
    T --> G
    G -->|Có| OK["PASS"]
    G -->|Không| NO["FAIL"]
```

CLI cố định requirement, base commit và `--test-cmd`. Controller áp nội dung file hoàn chỉnh rồi tạo diff xác định, lưu `proposal.diff` và chạy lệnh test đã cấu hình. Lệnh đó có thể gồm cả example tests và property-based suite với seed cố định. Repo có property engine và suite `clamp`. Việc chọn suite thuộc `--test-cmd`. Reviewer chạy task riêng với requirement, diff và test evidence trong context mới. Tool đọc của reviewer trỏ tới worktree chứa bản sửa của producer. Controller quyết định `PASS` bằng `tests.passed and decision == "APPROVE"` và ghi `review.json`. Với UAV, verifier xác định verdict từ bằng chứng. [code.py](../src/aeroforge/code.py) · [orchestrator.py](../src/aeroforge/application/orchestrator.py) · [role_runner.py](../src/aeroforge/application/role_runner.py) · [PatchProposal.v2.json](../contracts/model/PatchProposal.v2.json) · [worktree.py](../src/aeroforge/infrastructure/sandbox/worktree.py) · [PROPERTY_TESTS.md](PROPERTY_TESTS.md) · [clamp_properties.py](../src/aeroforge/verification/clamp_properties.py) · [uav_verifier.py](../src/aeroforge/verification/uav_verifier.py)

## 4. Kết quả kiểm chứng hiện có

| Đợt | Kết quả ghi nhận | Nguồn |
| --- | --- | --- |
| Soak qua service worker | Soak 1 phát hiện task mắc ở `VERIFYING`. Sau F1, 3 task được tự finalize khi restart. Soak 2 có 12/12 mục tiêu an toàn `COMPLETED/PASS` và 1 mục tiêu bị admission từ chối. Chạy lại sau F2 cho `FAILED/REJECTED` sau 1 attempt. | [STATUS.md](../STATUS.md) |
| Holdout reviewer v1 | `reviewer_qwen35` có 1/10 false PASS, 0/10 false FAIL. `coder_qwen3_30b` có 0/10 ở cả hai. Citation holdout đạt recall@10 20/20 và citation correctness 181/181. | [ADR-013](../ADR/ADR-013-local-model-capacity.md) |
| Holdout reviewer v2, có test evidence | `coder_qwen3_30b`: 0/40 false PASS, 0/40 false FAIL. `reviewer_qwen35`: 1/40 ở mỗi chỉ số. `reviewer_qwen35_think`: 0/30 ở mỗi chỉ số trong lần đo được ghi nhận. | [ADR-013](../ADR/ADR-013-local-model-capacity.md) |
| Test-blind, 40 ca | Visible tests đều pass. `coder_qwen3_30b` và `reviewer_qwen35` bỏ sót 20/20 ca lỗi, false reject 0/20. Prompt strict của `coder_qwen3_30b` bỏ sót 0/20 nhưng false reject 20/20. `reviewer_qwen35_think` bỏ sót 10/20, false reject 0–1/20, output invalid 2–4/40. | [ADR-013](../ADR/ADR-013-local-model-capacity.md) · [review_blind_v1.jsonl](../evals/holdout/review_blind_v1.jsonl) |
| Property eval P1 | Suite `clamp` bắt 20/20 ca lỗi, 0/20 ca sạch bị đánh trượt khi chạy lại với seed 0 và 500 ví dụ/property. Phạm vi là blind holdout của `clamp`. | Git `337e5dd` · [property_eval.py](../evals/runners/property_eval.py) · [PROPERTY_TESTS.md](PROPERTY_TESTS.md) |
| `code_change` G1/G1b | E2E PASS với `qwen3-coder:30b` ở cả producer và reviewer. Patch `c457e128…` áp lại độc lập trên repo sạch, 6/6 tests pass. | [STATUS.md](../STATUS.md) |

## 5. Timeline thực hiện từ đầu đến cuối

Mốc triển khai lấy theo ngày commit trong `git log` (UTC+7). Ngày review đặc tả lấy từ ngày chốt ghi trong [MASTER_SPEC.md](MASTER_SPEC.md). Lịch sử Git bắt đầu ở M1 nên ngày cleanup riêng chưa xác định.

```mermaid
timeline
    title Mốc triển khai AeroForge
    Trước M1 : Cleanup, chưa có ngày trong Git
             : 05/12/2026 chốt đặc tả
    07/12/2026 : M1–M6, nền tảng và vertical slice no-AI
    08/12/2026 : GPU server, M7–M9, holdout v1
               : M10–M11c, SITL và verifier
               : M13, M14 rồi M12a/M12b
               : G1/G1b, lặp SITL và holdout v2
               : Service worker, test-blind, soak và F1/F2
               : P1, single-GPU và deadline reviewer 600 s
    Còn mở : Chạy lại code_change với producer qwen3.5
            : Đo vận hành khi chia sẻ GPU và mở rộng test chống bỏ sót
```

| Pha | Nội dung | Trạng thái |
| --- | --- | --- |
| Trước M1 | Cleanup/bootstrap và spec review. Thiết kế greenfield, repo cũ giữ read-only để tham khảo. [MASTER_SPEC.md](MASTER_SPEC.md) · [ADR-001](../ADR/ADR-001.md) | Đặc tả ghi chốt 05/12. Git chưa có commit cleanup riêng. |
| 07/12 · M1–M6 | Foundation → FSM/SQLite → worker lease/fencing → CAS → FTS5/citation → vertical slice no-AI. Git `8417ab1`–`78fef79`. | Đã triển khai |
| 08/12 · Server, M7–M9, holdout v1 | Kết nối GPU server, smoke Ollama, model gateway, tool gateway và sandbox, orchestrator và holdout độc lập. Git `496f704`–`a7d5753`. | Đã triển khai và đo |
| 08/12 · M10–M11c | Admission, simulator lease, PX4 SITL, verifier/replay và E2E từ goal tới `COMPLETED`. Git `2c2bd0c`–`7927fce`. | Đã triển khai và chạy thật |
| 08/12 · M13, M14, M12a/b | Knowledge promotion, backup/restore, lifecycle và đóng gói, sau đó HTTP API và SPA. Git `42b072f`–`369b97c`. | Đã triển khai |
| 08/12 · G1/G1b, holdout v2 | E2E `code_change`, chuyển full-file edits, sửa lỗi preflight SITL và mở rộng holdout. Git `bd8e3a3`–`79d282b`. | Đã triển khai và đo |
| 08/12 · Service, soak, F1/F2 | Init và systemd, test-blind, đổi reviewer mặc định, finalize UAV từ CAS và xử lý admission rejection trong cùng attempt. Git `a4b146b`, `a8cca96`, `65127b4`, `1166860`, `3e27b50`. | Đã triển khai và chạy lại soak/rejection theo STATUS |
| 08/12 · P1 và single-GPU | Property engine và eval `clamp`. Đổi producer sang `coder_primary` để vừa một GPU 12 GB. Deadline role reviewer tăng thành 600 s. Git `337e5dd`–`e5dac4e`. | Đã triển khai |
| Còn mở · E2E | Đo lại `code_change` với producer `qwen3.5`, reviewer `reviewer_qwen35_think` và test gate cấu hình suite phù hợp. [STATUS.md](../STATUS.md) · [ADR-013](../ADR/ADR-013-local-model-capacity.md) | Chưa có kết quả E2E được ghi cho cấu hình mới |
| Còn mở · GPU dùng chung | Đo chất lượng vận hành khi dự án khác cùng dùng GPU, gồm khả năng nạp model, latency và timeout. [ADR-013](../ADR/ADR-013-local-model-capacity.md) | Đã giảm footprint và tăng deadline, còn thiếu phép đo xác nhận khi tranh chấp tài nguyên |
| Còn mở · Reviewer | Mở rộng deterministic/property suites và đo lại trên lỗi test-invisible ngoài `clamp`. Reviewer mặc định còn bỏ sót 10/20 trên holdout hiện tại. [ADR-013](../ADR/ADR-013-local-model-capacity.md) · [PROPERTY_TESTS.md](PROPERTY_TESTS.md) | Còn khoảng trống phát hiện lỗi |
