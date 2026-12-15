# AeroForge — Kiến trúc chi tiết, đầu vào và đầu ra

Trạng thái tại commit `dde4510` (15/12/2026). Tài liệu này mô tả hệ thống **đang chạy**. Sơ đồ tổng quan và lịch sử ở [KIEN_TRUC.md](KIEN_TRUC.md), ảnh ở [images/](images/), API đầy đủ ở [API.md](API.md).

---

## 1. Tóm tắt

AeroForge là hệ thống điều phối AI có giới hạn quyền, gồm hai luồng chính:

| Luồng | Đầu vào chính | Đầu ra chính | Ai quyết định PASS |
|---|---|---|---|
| **Thử nghiệm UAV** | Mục tiêu bay bằng ngôn ngữ tự nhiên + model profile | Contract đã duyệt, telemetry, sự kiện bay, `verification.json`, verdict `PASS/FAIL/NOT_VERIFIED` | Verifier deterministic tính lại từ telemetry |
| **code_change** | Repo Git + requirement Markdown + lệnh test | Patch (`proposal.diff`), kết quả test, `review.json`, verdict `PASS/FAIL` | Test deterministic **và** reviewer APPROVE |

Nguyên tắc xuyên suốt: **output của model là dữ liệu không tin cậy**. Model chỉ *đề xuất*; mọi quyết định cho phép, thực thi và chấm điểm do code deterministic, policy có phiên bản và bằng chứng băm SHA-256 thực hiện.

Phạm vi: chỉ mô phỏng PX4 SITL. Không điều khiển UAV vật lý.

---

## 2. Kiến trúc hệ thống (triển khai hiện tại)

```mermaid
flowchart LR
    subgraph Laptop["Laptop dev"]
        CI["scripts/ci.sh<br/>ruff · mypy · import-linter · pytest"]
        T["SSH tunnel :11435 → server :11436"]
    end
    subgraph Server["aeroforge-server (2× RTX 3060 12 GB, dùng chung)"]
        subgraph User["systemd --user (linger)"]
            OL["aeroforge-ollama<br/>127.0.0.1:11436"]
            WK["aeroforge-worker<br/>Restart=on-failure"]
            WD["aeroforge-watchdog.timer<br/>mỗi 1 phút"]
            API["api serve :8780<br/>(chạy khi cần)"]
        end
        DB[("SQLite WAL<br/>/opt/aeroforge/data/state.sqlite3")]
        CAS[("CAS sha256<br/>/opt/aeroforge/data/cas/")]
        SSHL["SSH loopback<br/>aeroforge-sim → 127.0.0.1:2222"]
        PX4["Docker PX4 SITL + Gazebo<br/>image ghim digest"]
        GPU["GPU 0 + GPU 1"]
    end
    T --> OL
    WK --> DB & CAS
    WK -->|HTTP| OL --> GPU
    WK --> SSHL --> PX4
    WD --> DB
    API --> DB & CAS
```

| Thành phần | Chi tiết |
|---|---|
| Thư mục | `/opt/aeroforge/{app, venv, data, logs, runtime, sitl}` |
| Cấu hình | `~/.config/aeroforge/worker.env` (xem §7.1) |
| Ollama riêng | `aeroforge-ollama.service`: đọc kho model hệ thống ở chế độ chỉ đọc (`OLLAMA_NOPRUNE=1`), `FLASH_ATTENTION=1`, `KV_CACHE_TYPE=q8_0`, `SCHED_SPREAD=1`, 1 model, 1 request song song. `qwen3.5` nạp 7.0 GB, 100% GPU, ~28 token/s. Không phụ thuộc `ollama.service` hệ thống. |
| Worker | Claim task `READY`, gia hạn lease bằng heartbeat, chạy handler `aeroforge.workers.uav_experiments:handle`. |
| Watchdog | `python -m aeroforge.ops watchdog --once`: kiểm tra health, thu hồi lease hết hạn, finalize task UAV còn ở `VERIFYING`. |
| Mô phỏng | Worker gọi SSH tới alias `aeroforge-sim` (key chỉ chấp nhận từ `127.0.0.1`), runner chạy PX4 SITL trong Docker với khóa độc quyền và simulator lease có fencing token. |
| Image PX4 | `px4io/px4-sitl-gazebo@sha256:29a5a1b5…8036e`, PX4 `v1.18.0-beta1-660-g61907962c9`, world `default` (sha256 `457a363a…79b2`). SBOM: [sbom/px4-sitl-gazebo.dpkg.tsv](sbom/px4-sitl-gazebo.dpkg.tsv). |
| Triển khai code | `git ls-files` → `rsync --files-from` vào `/opt/aeroforge/app`, rồi restart worker. Hướng dẫn: [deploy/systemd/README.md](../deploy/systemd/README.md). |

---

## 3. Kiến trúc mã nguồn

Python 3.12, chỉ dùng thư viện chuẩn ở lõi (~8.200 dòng code, ~4.900 dòng test, 298 test). Ngoại lệ: `mavsdk` chỉ dùng trong runner trên máy mô phỏng.

```mermaid
flowchart TB
    subgraph Entry["Điểm vào"]
        CLI["code.py · uav.py · slice.py"]
        API["api/"]
        W["workers/"]
        O["ops/"]
        UI["ui/dist (SPA)"]
    end
    subgraph Core["Lõi"]
        A["application/<br/>use case, gateway, pipeline"]
        D["domain/<br/>FSM, kiểu dữ liệu"]
        V["verification/<br/>verifier, property engine"]
    end
    subgraph Adapt["Adapter"]
        I["infrastructure/<br/>SQLite, CAS, Ollama, sandbox, SSH"]
        R["uav_runner/<br/>Docker, MAVSDK, bằng chứng"]
    end
    CF[("contracts/ · policies/")]
    UI -.HTTP.-> API
    CLI & API & W & O --> A
    A --> D
    A <--> V
    I --> A & D
    W --> R
    CF -.-> A & V
```

| Package | Trách nhiệm |
|---|---|
| `domain` | Task FSM (13 trạng thái, 19 cạnh), lease, kiểu dữ liệu UAV/artifact/knowledge/model/tool. Không import tầng nào khác. |
| `application` | Orchestrator, TaskService, ControlPlane, UAV pipeline + admission + finalization, Model Gateway, Tool Gateway, RoleRunner, knowledge, lessons. |
| `infrastructure` | Repository SQLite + 10 migration, CAS, adapter Ollama, sandbox (worktree + bwrap + systemd-run), SSH executor. |
| `workers` | Vòng lặp claim/heartbeat/cancel, handler UAV. |
| `verification` | Verifier UAV (18 check), replay CLI, property engine stdlib, suite `clamp`. |
| `uav_runner` | Khởi chạy container PX4, điều khiển bay qua MAVSDK, ghi bằng chứng append-only, finalize manifest. |
| `api` | HTTP server stdlib, Bearer token, phục vụ SPA với CSP `default-src 'self'`. |
| `ops` | init, backup/restore/verify-backup, health, watchdog, retention. |

Ràng buộc import do [.importlinter](../.importlinter) kiểm trong CI: `domain` không import tầng ngoài; `application` không import `infrastructure`/`api`; `verification` không import `uav_runner`.

### 3.1 Task FSM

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

Trạng thái cuối: `COMPLETED`, `FAILED`, `DEAD_LETTER`, `CANCELLED`. Mọi ghi trạng thái kiểm fencing token, nên worker cũ đã mất lease không thể ghi đè.

---

## 4. Kiến trúc AI Agent

### 4.1 Vai trò (role)

Mọi role có ngân sách 24.000 token vào, 4.096 token ra, tối đa 6 lượt gọi model.

| Role | Tool được phép | Deadline | Schema đầu ra | Model mặc định |
|---|---|---:|---|---|
| planner | `repo.read`, `repo.list`, `knowledge.search`, `artifact.read` | 180 s | `Plan.v1` | `coder_primary` |
| research | `knowledge.search` | 180 s | `ResearchClaims.v1` | — |
| design | `artifact.read` | 180 s | `DesignArtifact.v1` | — |
| code | `repo.read`, `repo.list` | 180 s | `PatchProposal.v2` | `coder_primary` |
| reviewer | `repo.read`, `repo.list` | 600 s | `ReviewVerdict.v1` | `reviewer_qwen35_think` |
| knowledge_curator | `repo.read`, `repo.list`, `knowledge.search`, `artifact.read` | 180 s | `LessonCandidate.v1` | — |
| uav_experiment | *(không có)* | 180 s | `UavExperimentProposal.v1` | `coder_primary` |

### 4.2 Model registry ([registry.json](../contracts/model/registry.json))

| Profile | Model | Digest | Ghi chú |
|---|---|---|---|
| `coder_primary` | `qwen3.5:latest` Q4_K_M | `6488c96f…` | Mặc định cho producer và UAV |
| `reviewer_qwen35_think` | `qwen3.5:latest` | `6488c96f…` | Reviewer mặc định, `thinking: true` |
| `reviewer_qwen35` | `qwen3.5:latest` | `6488c96f…` | Không thinking, tùy chọn |
| `coder_qwen3_30b` | `qwen3-coder:30b` Q4_K_M | `06c1097e…` | Tùy chọn, cần ~20 GB VRAM |

Tất cả: provider `ollama`, context cap 32.768, không fallback. Gateway kiểm digest model trước khi gọi, ghi trace (hash request, hash registry, latency, usage, outcome) vào bảng `model_traces`.

### 4.3 Tool Gateway — thứ tự kiểm tra

```mermaid
flowchart LR
    M["Yêu cầu tool từ model<br/>(không tin cậy)"] --> S["1. Schema"] --> R["2. Allowlist role"] --> A["3. ACL dự án"] --> P["4. Đường dẫn trong worktree"] --> Q["5. Quota + idempotency"] --> H["6. Phê duyệt (nếu cần)"] --> B["Sandbox bwrap<br/>trong systemd-run scope<br/>không mạng, cgroup limit"]
```

Audit được ghi trước khi thực thi. Phê duyệt gắn với digest của đúng request và hết hạn sau 15 phút.

### 4.4 Gate của code_change

```mermaid
flowchart LR
    F["Requirement đóng băng<br/>+ base commit + test_argv"] --> P["Planner"] --> C["Producer<br/>PatchProposal.v2<br/>(full-file edits)"]
    C --> D["Controller áp edit<br/>→ diff deterministic"] --> T["Test trong sandbox<br/>(example + property)"]
    T --> R["Reviewer<br/>context mới"]
    T & R --> G{"tests_passed<br/>AND APPROVE?"}
    G -->|Có| OK["PASS"]
    G -->|Không| NO["FAIL"]
```

### 4.5 Tri thức và lesson

- Nguồn được ingest thành `source_versions` → `chunks`, tìm bằng SQLite FTS5/BM25. Citation ghim version, chunk, hash, khoảng ký tự và trích đoạn; luôn kiểm lại được với bytes gốc trong CAS.
- Lesson: `CANDIDATE` → (reviewer độc lập) → `VALIDATED` hoặc `REJECTED`; nguồn đổi → `STALE`; regression hỏng hoặc thu hồi → `REVOKED`. Chỉ lesson `VALIDATED` được dùng lại.

---

## 5. Đầu vào và đầu ra theo từng luồng

### 5.1 Thử nghiệm UAV

**Cách gửi**

| Kênh | Lệnh / request |
|---|---|
| API | `POST /api/experiments` với `{"goal": "...", "profile": "coder_primary"}` → `202 {"task_id": "..."}` |
| CLI (chạy trực tiếp) | `python -m aeroforge.uav run --data-dir DIR --profile coder_primary --goal "..."` |
| Soak | `python scripts/soak.py --data-dir DIR --rounds N [--profile P] [--timeout-s S]` |

**Đầu vào**

| Đầu vào | Nguồn | Nội dung |
|---|---|---|
| Mục tiêu bay | Người dùng | Văn bản tự do, ví dụ "Bay hình tam giác cạnh 12 m ở độ cao 6 m" |
| Model profile | Người dùng | Khóa trong registry |
| Đề xuất của model | Role `uav_experiment` | `UavExperimentProposal.v1`: `rationale` + `inputs {takeoff_alt_m, waypoints[{north_m, east_m}], cruise_speed_mps, home_tolerance_m}` |
| Policy admission | [policies/uav.v1.json](../policies/uav.v1.json) | Image digest được phép, PX4 release, world sha256, `max_duration_s: 300` |
| Contract schema | [contracts/uav/experiment.v1.json](../contracts/uav/experiment.v1.json) | Giới hạn bên dưới |
| Policy verifier | [policies/uav_verifier.v1.json](../policies/uav_verifier.v1.json) | Ngưỡng chấm bên dưới |

**Giới hạn admission (envelope)**

| Tham số | Khoảng hợp lệ |
|---|---|
| `takeoff_alt_m` | 2 – 30 m |
| `waypoints` | 1 – 5 điểm, mỗi tọa độ `north_m`/`east_m` trong −200 … 200 m tính từ home |
| `cruise_speed_mps` | 1 – 10 m/s |
| `home_tolerance_m` | 0.5 – 5 m |
| Nhiệm vụ | Cố định `takeoff_navigate_rth_land.v1` |

Đề xuất ngoài khoảng → `admission: REJECTED`, task `FAILED` ngay trong 1 lần, **không bay**.

**Ngưỡng verifier**

| Ngưỡng | Giá trị |
|---|---|
| Số mẫu tối thiểu / tần số tối thiểu | 100 mẫu / 5 Hz |
| Khoảng hở telemetry tối đa | 1.0 s |
| Sai số độ cao cất cánh | 1.0 m |
| Bán kính coi là tới waypoint | 2.0 m |
| Sai số về home tối đa | 2.0 m (lấy min với `home_tolerance_m`) |
| Độ cao tối đa / geofence | 40 m / 250 m |
| Độ tươi bằng chứng | ≤ 3600 s |
| Trình tự bắt buộc | `takeoff` → `waypoint_{n}` → `return_to_launch` → `landed_and_disarmed` |

18 check: `artifact_inventory`, `contract_policy`, `evidence_format`, `evidence_readable`, `finalization`, `geofence`, `home_position`, `landed_and_disarmed`, `lifecycle`, `max_altitude`, `min_samples`, `records_present`, `return_to_launch`, `runner_reference`, `takeoff`, `telemetry_gaps`, `telemetry_rate`, `verification_inputs` (và check theo từng waypoint).

**Đầu ra (lưu trong CAS, băm SHA-256)**

| File | Nội dung |
|---|---|
| Requirement đóng băng | `{"workflow": "uav_experiment", "goal": ...}`, ghim vào `requirement_versions` |
| `contract.json` | Contract `uav.experiment.v1` đã duyệt, gồm simulator, inputs, `policy_ref`, `verifier_ref`. Bản sao `submitted.json` được gửi sang runner qua SCP; runner kiểm admission lại trước khi bay |
| `telemetry.jsonl` | Mỗi dòng một mẫu: `t, monotonic_s, lat, lon, rel_alt, north, east, down, vx, vy, vz, armed, in_air, flight_mode, landed_state, battery` |
| `events.jsonl` | Sự kiện vòng đời bay theo thứ tự |
| `ground_truth.json` | `home_position`, `final_position`, `distance_to_home_m` |
| `manifest.json` | Danh sách và hash các file bằng chứng, `run_id`, hash runner |
| `verification.json` | Verdict `PASS/FAIL/NOT_VERIFIED` + kết quả từng check `{name, ok, detail}` |
| `result.json` | `admission`, `verdict`, `fencing_token`, `artifact_hashes` |

Đầu ra CLI `uav run`:

```json
{"task_id": "...", "run_id": "...", "admission": "ADMITTED", "verdict": "PASS",
 "artifact_hashes": {"contract.json": "…", "telemetry.jsonl": "…", "verification.json": "…"}}
```

Mã thoát 0 khi `PASS`, 1 trong mọi trường hợp khác. API: `GET /api/experiments/{task_id}` trả `state, run_id, admission, verdict, contract, verification_checks, telemetry` (tối đa 500 điểm `{t, north, east, rel_alt}`).

Chạy lại verifier độc lập trên bằng chứng: `python -m aeroforge.verification replay EVIDENCE_DIR --contract contract.json [--policy ...]`.

### 5.2 code_change

**Lệnh**

```sh
python -m aeroforge.code run --data-dir DIR --repo REPO --requirement REQ.md \
  --test-cmd "python -m aeroforge.verification.properties property_suite:SUITE --seed 0 --examples 500" \
  [--producer-profile coder_primary] [--reviewer-profile reviewer_qwen35_think]
```

**Đầu vào**

| Đầu vào | Yêu cầu |
|---|---|
| `--repo` | Repo Git; base là `HEAD` tại lúc chạy |
| `--requirement` | Markdown, **phải có** mục `## Acceptance` với danh sách gạch đầu dòng |
| `--test-cmd` | Lệnh test, tách thành argv không qua shell (1–64 đối số) |
| Producer output | `PatchProposal.v2`: `rationale` + 1–10 `edits {path, new_content ≤ 64 KiB}` |
| Reviewer output | `ReviewVerdict.v1`: `verdict APPROVE/REJECT` + `findings[]` |

**Đầu ra**

| Đầu ra | Nơi lưu |
|---|---|
| Requirement đóng băng (`markdown`, `acceptance_criteria`, `base_commit`, `test_argv`) | CAS |
| `proposal.diff` | CAS, artifact revision |
| Kết quả test, `review.json` | CAS |
| Task, trace model, audit tool | `DIR/code.sqlite3` |
| Worktree sandbox | `DIR/worktrees/` |

Stdout:

```json
{"task_id": "...", "verdict": "PASS", "tests_passed": true,
 "reviewer_verdict": "APPROVE", "patch_sha256": "...", "attempts": 3}
```

Mã thoát 0 khi `PASS`. Lỗi patch/test in ra stderr. Patch **không** được tự áp vào repo gốc; người dùng lấy `proposal.diff` từ CAS để áp.

### 5.3 Vertical slice không AI

`python -m aeroforge.slice run --data-dir DIR --question "..."`: ingest nguồn mẫu, tìm FTS5, sinh câu trả lời có citation qua worker bền vững. Dùng để kiểm tra lõi khi không có model hoặc không có mạng.

### 5.4 Vận hành (`python -m aeroforge.ops`)

| Lệnh | Đầu vào | Đầu ra |
|---|---|---|
| `init` | `--data-dir` | Tạo thư mục, migrate DB; JSON `{database, schema_version}` |
| `backup DEST [--keep N]` | DB + CAS | Snapshot nhất quán, xoay vòng giữ N bản |
| `verify-backup SNAPSHOT` | Snapshot | Kiểm tính toàn vẹn |
| `restore SNAPSHOT` | Snapshot | Khôi phục DB + CAS |
| `health` | DB, đĩa, queue, worker, simulator lease, model | Báo cáo JSON (giống `GET /api/health`) |
| `watchdog --once` | DB | Thu hồi lease hết hạn, finalize `VERIFYING`, ghi `ops_history` |

### 5.5 HTTP API (tóm tắt)

| Method + path | Mục đích |
|---|---|
| `GET /api/health` | Không cần token |
| `GET /api/tasks`, `GET /api/tasks/{id}` | Danh sách / chi tiết task, attempt, audit |
| `POST /api/tasks/{id}/cancel` | Hủy task |
| `GET /api/experiments`, `GET /api/experiments/{id}`, `POST /api/experiments` | Thử nghiệm UAV |
| `GET /api/artifacts/{id}/revisions`, `…/revisions/{n}/content`, `…/diff?from=&to=` | Artifact và diff |
| `GET /api/knowledge/search?q=` | Tìm tri thức có citation |
| `GET /api/lessons?status=` | Lesson |
| `POST /api/approvals/{id}` | `APPROVE`/`REJECT` một tool call đang chờ |

Mặc định bind `127.0.0.1:8780`; mở ra ngoài cần `--allow-remote`. Mã lỗi: 400, 401, 403, 404, 409, 413, 415, 500. Chi tiết: [API.md](API.md).

---

## 6. Lưu trữ

### 6.1 SQLite (WAL, `synchronous=FULL`)

| Migration | Bảng |
|---|---|
| 001 init | `projects`, `requirement_versions`, `tasks`, `task_attempts`, `audit_events`, `outbox` |
| 002 durable worker | `task_effects` |
| 003 artifacts | `artifacts`, `artifact_revisions` |
| 004 knowledge | `sources`, `source_versions`, `chunks`, `chunks_fts` |
| 005 slice | `reviews`, `lesson_candidates`, `slice_runs` |
| 006 | `model_traces` |
| 007 tool gateway | `project_tool_acl`, `approvals` (mở rộng `audit_events`) |
| 008 | `sim_leases` |
| 009 | `lesson_events` |
| 010 | `ops_history` |

File DB: `state.sqlite3` cho worker/API/UAV; `code.sqlite3` cho code_change.

### 6.2 CAS

`DATA_DIR/cas/sha256/…`: nội dung bất biến theo SHA-256. Bản ghi trong SQLite chỉ giữ digest. Mọi bằng chứng đọc lại từ CAS trước khi chấm, nên sửa trộm file sẽ bị phát hiện (đã kiểm: 0 PASS giả trên bằng chứng bị sửa).

---

## 7. Cấu hình

### 7.1 Biến môi trường

| Biến | Ý nghĩa | Giá trị trên server |
|---|---|---|
| `AEROFORGE_DATA_DIR` | Thư mục dữ liệu | `/opt/aeroforge/data` |
| `AEROFORGE_WORKER_HANDLER` | Handler của worker | `aeroforge.workers.uav_experiments:handle` |
| `AEROFORGE_OLLAMA_URL` | Endpoint Ollama | `http://127.0.0.1:11436` |
| `AEROFORGE_SIM_HOST` | SSH alias máy mô phỏng (mặc định `aeroforge-server`) | `aeroforge-sim` |
| `AEROFORGE_SIM_ROOT` | Thư mục gốc trên máy mô phỏng | `/opt/aeroforge` |
| `AEROFORGE_API_TOKEN` | Bearer token API | đặt khi chạy API |
| `AEROFORGE_API_APPROVER` | Danh tính người phê duyệt gắn với token | đặt khi chạy API |
| `PYTHONPATH` | | `/opt/aeroforge/app/src` |

### 7.2 Tệp cấu hình có phiên bản (trong Git)

| Tệp | Vai trò |
|---|---|
| `contracts/model/registry.json` | Model profile, digest, context cap |
| `contracts/model/*.v*.json` | Schema output của từng role |
| `contracts/roles/*.json` | Prompt, tool allowlist, deadline, budget của 7 role |
| `contracts/uav/experiment.v1.json` | Contract thử nghiệm UAV |
| `policies/tools.v1.json` | Policy tool, quota, phê duyệt |
| `policies/knowledge.v1.json` | Policy tri thức và lesson |
| `policies/uav.v1.json`, `policies/uav_verifier.v1.json` | Admission và ngưỡng verifier |

Contract và policy được băm và ghim vào `contract.json` (`policy_ref`, `verifier_ref`), nên luôn biết một lượt bay đã được chấm theo phiên bản quy tắc nào.

---

## 8. Kết quả kiểm chứng và giới hạn

| Hạng mục | Kết quả |
|---|---|
| CI | 298 test pass, 0 skip |
| Soak UAV qua worker (qwen3.5) | 12/12 lượt bay an toàn PASS, mục tiêu không an toàn bị từ chối |
| code_change E2E (qwen3.5) | PASS, đã kiểm chứng độc lập trên repo sạch |
| Reviewer khi test bắt được lỗi | 0/30 PASS sai, 0/30 FAIL sai |
| Reviewer khi test không bắt được lỗi | Bỏ lọt 10/20 |
| Property suite trên cùng bộ đó | Bắt 20/20, không reject nhầm |
| Chạy không mạng, backup/restore | Đạt |

**Giới hạn đã biết**

1. Reviewer bỏ lọt khoảng một nửa lỗi mà test không bắt được; test deterministic/property là cổng chặn chính.
2. Bộ property hiện chỉ có cho `clamp`; task code khác cần viết suite tương ứng.
3. Máy chủ dùng chung: khi tổng VRAM trống dưới ~7 GB, model chậm hoặc timeout (timeout không bao giờ thành PASS).
4. Chỉ mô phỏng SITL; chưa có thành phần nào cho UAV vật lý.
