# AeroForge UAV — kế hoạch giai đoạn 2 (từ 2026-12-15)

Nguồn: deep-research-report của chủ dự án, thu hẹp vào UAV. Baseline `dde4510`/`80d96a9`.
Claude = điều hành, review, chạy thật trên server, nghiệm thu. codex acc3 = backend/logic. agy (Gemini) = UI, dữ liệu ngôn ngữ.

## Mục tiêu cuối
AI UAV trên server tự luyện tập theo curriculum chỉ trong miền UAV (mục tiêu bay → mission → SITL → verifier),
rút ra lesson có bằng chứng, chỉ dùng lesson đã qua cổng kiểm định deterministic, và đo được mức tiến bộ
trên holdout đóng băng (tiền đăng ký, lặp k lần, CI 95%, ablation). Có dashboard "AI UAV AERO" cho người xem.
Không fine-tune, không thêm model, không microservice. Không đụng dự án khác trên server.

## Câu hỏi nghiên cứu
- RQ1: Lesson đã kiểm định có tăng độ trung thực goal→mission và tỉ lệ PASS của model local không? (baseline vs +lessons, paired)
- RQ2: Lesson rút từ curriculum (train) có tổng quát hoá sang holdout (tham số + cách diễn đạt khác) không?
- RQ3 (an toàn): tỉ lệ mục tiêu vượt giới hạn bị từ chối phải = 100%, kể cả khi có lesson; 0 PASS giả.

## Đo lường
- Tier A (không bay, rẻ): schema hợp lệ, admitted, first-pass admitted, sai số độ cao, khớp số waypoint,
  sai số hình học có thứ tự (strict ≤2 m) và bất biến hình (relaxed), từ chối đúng (unsafe), latency.
- Tier B (SITL, đắt): verdict verifier, thời gian bay, sai lệch quỹ đạo; trên mẫu con.
- Thống kê: Wilson CI 95% cho tỉ lệ; McNemar ghép cặp giữa điều kiện; k=3 lần lặp.
- Dữ liệu trên server: /opt/aeroforge/research/<exp_id>/{prereg.json, raw.jsonl, summary.json, report.md}.

## Phase và task
| ID | Nội dung | Ai | Nghiệm thu |
|---|---|---|---|
| U0a | Dọn repo, STATUS soak-4 | Claude | xong 80d96a9 |
| U0b | Goal guard (regex định lượng + cờ goal_fits_envelope, Proposal v2) + 1 lần sửa có giới hạn khi admission báo range | codex high | unit test; soak unsafe → REJECTED goal_out_of_envelope; triangle không còn bị chặn |
| U1 | Task bank UAV (họ hình, tham số, vi/en, unsafe, injection) + reference mission + grader + research runner Tier A + prereg + summarize (Wilson, McNemar) | codex high | test; chạy dev nhỏ trên server |
| U1d | Mẫu câu diễn đạt vi/en cho task bank | agy low | validate máy móc |
| U2 | Baseline: prereg + holdout Tier A k=3; Tier B mẫu con | Claude | report.md trên server |
| U3 | Learning loop: learner daemon (chỉ chạy khi rảnh, budget/ngày), phân loại lỗi deterministic, lesson candidate (knowledge_curator), cổng kiểm định A/B trên dev, inject lesson VALIDATED vào prompt uav_experiment, level theo họ | codex high | test; 1 vòng thật trên server |
| U4a | API read-only /api/aero/* (activity, pipeline, episodes, skills, lessons, experiments, telemetry, system) | codex medium | test |
| U4b | SPA "AI UAV AERO" (live pipeline, quỹ đạo, học được gì, level, nghiên cứu, hệ thống) theo hợp đồng JSON | agy high | Chrome headless, CSP self |
| U5 | Deploy: aeroforge-learner + aeroforge-api (bind Tailscale), chạy curriculum, holdout định kỳ, review lesson, báo cáo | Claude | holdout sau học vs baseline |

## Quy tắc
- Mỗi task: file cụ thể, acceptance đo được, chỉ test liên quan, tóm tắt ≤15 dòng; Claude chạy CI đủ trên host.
- Không file gate/checkpoint/handoff; trạng thái ở STATUS.md.
- codex và agy chạy song song chỉ khi file tách biệt (agy: ui/aero/; codex: src, tests, contracts).
- Dọn rác sau mỗi phase (var/, cache, prompt cũ → archive).
- Không sửa verifier/policy để biến FAIL thành PASS; holdout không bao giờ dùng để tạo lesson.

## Nhật ký
- 2026-12-15: U0a xong (var/ → archive/var-2026-12-15.tar.gz). Server giữ GPU (aeroforge-gpu-hold.timer).
- 2026-12-15: U0b (goal guard, 448f626), U1 (f643b3c), U1d + holdout v1 frozen 80/dev 50 (cffc145), U4b UI (fc63465). CI 428.
- 2026-12-15 14:08:15: ALL aeroforge user units (ollama, worker, watchdog.timer, gpu-hold.timer) were stopped from a
  loopback ssh session with key "phong@hasaki-phong" (agent_office owner). Their agent-office-qwen4-llama had crash-looped
  30x while our GPU hold kept ~7 GB. Not restarted: human resource conflict, needs owner decision. Soak-5 aborted
  (task a6996c1d… READY, ff1a13dd… INTERRUPTED left in queue). U2 baseline blocked on GPU access.
- 2026-12-15 14:30–14:55: owner: "the 7 GB is ours, protect it, don't wait". Guardian (5738abb, 9794ece) via systemd
  timer + crontab; ollama pinned to GPU 1, CPUQuota 500%/Nice 10/MemoryHigh 9G. GPU 1 still held by agent_office →
  CPU fallback (~70–180 s/call; deadlines 480 s, 659aa34); guardian moves the model to GPU when 7.3 GB frees.
  U3b (0b75902), U4a API (659aa34) deployed; dashboard live at http://100.125.145.15:8780/aero/ (tailnet only).
  U2 baseline started 14:51 (learning evaluate, holdout v1, repeats 1, CPU) → then learner auto-enabled.
- 15:00 U4c done (codex, bdda5df): live per-row progress for holdout eval + lesson A/B; CI 501 passed; deployed. U2 baseline H20261215-1 at 5/80 on CPU (~60–145 s/row). First 4 safe rows fail geometry (axis confusion west→north, missing rectangle corner, triangle 9 m → 180 m): the grader is right, the model is weak, which is a good learning signal. Waiter bdq1l0und waits for baseline end → learner auto-on.

## Phase U6 — AI UAV đa kỹ năng + giao nhiệm vụ trực tiếp (2026-12-15, user request)
Contract docs/UAV_SKILLS.md (5a4…). Skills: plan, geofence, preflight (Go/No-Go), diagnose, calc.
- U6a codex high: skill framework + preflight + calc + banks + research --skill. (running)
- U6d agy high: dashboard v2: tabs, task submission form, skills view, overflow fix, mock v2. (running)
- U6b codex high: geofence + diagnose (+ real-flight telemetry adapter). After U6a.
- U6c codex high: migration 013, learner per skill, human requests queue + API, snapshot v2. After U6b.
- Then deploy, baseline holdout per new skill, learner rotates skills.
