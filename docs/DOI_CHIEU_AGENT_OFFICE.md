# Đối chiếu cơ chế duyệt: agent_office và AeroForge

Ngày 2026-12-15. Tài liệu chỉ đối chiếu và đề xuất, **chưa thay đổi code AeroForge**.

Nguồn đã đọc (chỉ đọc, không mở file token/secret):

- **agent_office** (trên máy chủ dùng chung): `orchestrator/policy.py`, `hook_policy.py`,
  `core.py` (policy_gate, create_approval, _apply_approval), `safety.py`, README, AGENTS.md.
- **AeroForge** tại commit `dde4510`: `application/tool_gateway.py`, `application/control_plane.py`,
  `infrastructure/db/tools.py`, `policies/tools.v1.json`, `contracts/roles/*.json`, `domain/task.py`,
  `api/server.py`.

## 1. Khác biệt gốc

| | agent_office | AeroForge |
|---|---|---|
| Agent | Claude Code, dùng tool tự do: Bash, Write, MCP… | Model local, chỉ trả JSON theo schema hoặc gọi tool trong allowlist |
| Rủi ro chính | Agent chạy một lệnh shell nguy hiểm | Model đề xuất sai, hoặc kết quả bị chấm sai |
| Cách chặn | Đoán loại hành động từ lệnh, rồi để người duyệt **trong lúc chạy** | Giới hạn tool từ đầu; hành động có tác động do code deterministic thực hiện sau admission, test và verifier |

Vì vậy không nên chép nguyên cơ chế của agent_office. Chỉ nên lấy những phần AeroForge đang thiếu.

## 2. Bảng đối chiếu chi tiết

| Khía cạnh | agent_office | AeroForge | Bên mạnh hơn |
|---|---|---|---|
| Điểm chặn | Hook PreToolUse chạy trước **mọi** tool call của Claude Code, gọi `POST /api/internal/policy` | `ToolGateway.call`: schema → role → ACL → path → quota → approval → sandbox | Tương đương |
| Nhận diện hành động | Khoảng 35 regex trên lệnh Bash (git_push, firmware_ota, mqtt_publish…). Tự ghi nhận là heuristic | Theo tên tool khai báo trong `policies/tools.v1.json`, không phải đoán | **AeroForge**: deterministic, không lách bằng cách viết lệnh khác được |
| Mức rủi ro | 4 mức: free / limited / approve / deny. Hành động lạ mặc định **approve** | `needs_approval` true/false. Tool lạ thì **từ chối** (UNKNOWN_TOOL) | AeroForge chặt hơn với thứ chưa biết; agent_office linh hoạt hơn |
| Sàn cứng | `HARD_FLOOR`: hành động vật lý luôn ≥ approve; tự duyệt, tắt cảnh báo, đọc secret luôn deny. Profile không hạ được | Không có khái niệm này. Chưa có tool vật lý; UAV chỉ mô phỏng, chặn bằng admission envelope cố định | **agent_office**, nếu sau này có thiết bị thật |
| Mức "limited" | Free tới N lần mỗi task, vượt thì chuyển sang approve | `quota.calls_per_task`, vượt thì từ chối luôn (QUOTA_EXCEEDED) | Khác cách, đều ổn |
| Khi cần duyệt | Tạo approval, task chuyển `waiting_approval`, hook **giữ tiến trình agent** và poll mỗi 1 s, tối đa khoảng 58 phút | Gateway trả `APPROVAL_REQUIRED` và ghi audit. Người duyệt APPROVE tạo một "vé" hạn 15 phút, phải gọi lại đúng request đó mới chạy. **Task không dừng.** FSM có trạng thái `WAITING_APPROVAL` nhưng chưa luồng nào dùng | agent_office có trải nghiệm liền mạch hơn |
| Gắn quyết định với nội dung | Lưu `tool_input`. Người duyệt **được sửa nội dung**; bản sửa được phân loại lại, đổi loại hành động thì trả 409 | Vé gắn SHA-256 của (policy hash, project, task, role, tool, idempotency key, args). Không sửa được; policy đổi thì vé mất hiệu lực | **AeroForge**: không thể duyệt A rồi chạy B |
| Hết hạn | Hết giờ chờ thì deny; hủy task thì approval thành expired | Vé hạn 15 phút, quá hạn trả APPROVAL_EXPIRED | Tương đương |
| Danh tính người duyệt | Nhiều người vận hành có tên. Token chỉ lưu SHA-256, đăng nhập cookie HttpOnly, chặn CSRF. Ghi `decided_by` và `decided_credential` | **Một** bearer token chung và **một** tên approver đặt qua biến môi trường. Không phân biệt được người | **agent_office** |
| Quy tắc 2 người | Có (`two_person_actions`): cần phiếu từ 2 credential khác nhau, không cho sửa nội dung, 1 người từ chối là xong | Không có | **agent_office** |
| Giới hạn số lần tác động | `actuation_log`: tối đa N lần cho mỗi (thiết bị, hành động) trong 1 giờ trượt, đếm lúc duyệt; vượt thì tự động từ chối | Có sim lease (mỗi lúc một mô phỏng) và admission envelope. Không có giới hạn theo thiết bị | agent_office (chỉ cần khi có thiết bị thật) |
| Interlock | Có registry interlock và nguồn trạng thái thiết bị. **Lệnh bảo vệ** (dừng khẩn) được miễn interlock và rate limit | Envelope tĩnh (độ cao, waypoint, tốc độ) trước khi bay; verifier sau khi bay | agent_office (chỉ cần khi có thiết bị thật) |
| Chống agent tự duyệt | Regex chặn lệnh chạm API duyệt hoặc token; middleware bắt token cho mọi route ghi | Model không có tool nào chạm tới API; API tách riêng bằng token | **AeroForge**: chặn theo cấu trúc, không dựa vào regex |
| Audit | Bảng append-only (trigger chặn UPDATE/DELETE) và **chuỗi băm SHA-256**, có hàm `audit_verify` | `audit_events` ghi mọi tool call kèm `request_sha256` và `policy_sha256`. **Chưa có trigger append-only, chưa có chuỗi băm** | **agent_office** |
| Fail-closed | Hook không gọi được orchestrator thì deny; cấu hình sandbox lỗi thì lệnh chạy `false` | Ghi audit lỗi thì không thực thi; mọi exception thành SANDBOX_ERROR | Tương đương |
| Sandbox | Tùy chọn, **mặc định tắt**. Khi bật: bwrap, netns riêng cho Bash | **Luôn bật**: bwrap + systemd-run, không mạng, không `$HOME`, chặn fork bomb | **AeroForge** |
| Học từ quyết định duyệt | Mỗi quyết định là một tín hiệu huấn luyện; không làm thay đổi policy | Lesson có vòng đời và review riêng; không lấy tín hiệu từ approval | Khác mục tiêu |
| Ai chấm PASS cuối | `done_check.py` theo profile | Test deterministic, property suite, verifier độc lập | Tương đương; AeroForge có verifier tính lại từ telemetry |

## 3. Tóm tắt điểm mạnh

**AeroForge mạnh hơn ở:** bề mặt tấn công nhỏ (không có shell cho model), vé duyệt gắn chặt với
request và phiên bản policy, sandbox luôn bật, và chặn tự duyệt bằng cấu trúc thay vì regex.

**agent_office mạnh hơn ở:** danh tính người duyệt, quy tắc 2 người, audit chống sửa có chuỗi băm,
và bộ an toàn cho thiết bị thật (sàn cứng, rate limit, interlock, miễn trừ cho lệnh bảo vệ).

## 4. Đề xuất cho AeroForge (chưa thực hiện)

Xếp theo mức ưu tiên. Mỗi mục đều nhỏ, kiểm thử được và gỡ được.

### Ưu tiên 1: nên làm sớm, áp dụng ngay cả khi chỉ mô phỏng

1. **Audit chống sửa.** Thêm trigger chặn UPDATE/DELETE trên `audit_events`. Ngoại lệ duy nhất là
   bước PENDING → kết quả cuối, chỉ được một lần. Thêm cột `prev_hash`/`row_hash` tạo chuỗi băm và
   lệnh `ops audit-verify`. Hiện ai ghi được vào SQLite là sửa được lịch sử mà không để lại dấu.
2. **Danh tính người duyệt.** Thay một token chung bằng nhiều approver có tên; file chỉ lưu SHA-256
   của token. Ghi credential vào quyết định duyệt và vào outbox. Đây là điều kiện cần cho mục 4.

### Ưu tiên 2: khi bắt đầu thật sự dùng approval

3. **Dùng trạng thái `WAITING_APPROVAL` có sẵn.** Khi worker gặp `APPROVAL_REQUIRED`, chuyển task
   RUNNING → WAITING_APPROVAL và trả lease, giải phóng GPU và mô phỏng. Khi duyệt xong thì
   WAITING_APPROVAL → READY và chạy lại đúng request đó; vé đã gắn digest nên an toàn. Các cạnh này
   **đã có trong FSM**, chỉ thiếu luồng xử lý. Cách này tốt hơn việc giữ tiến trình chờ cả giờ như
   agent_office.
4. **Quy tắc 2 người.** Thêm `approvals_required: 2` cho từng tool trong `policies/tools.v1.json`.
   Vé chỉ được tạo khi có đủ 2 phiếu từ 2 credential khác nhau, và vẫn gắn cùng một digest.

### Ưu tiên 3: chỉ khi tiến tới UAV thật hoặc phần cứng (hiện ngoài phạm vi)

5. **Sàn cứng cho hành động vật lý.** Tool có cờ `physical: true` thì bộ nạp policy phải từ chối
   cấu hình `needs_approval: false`, và bắt buộc quy tắc 2 người. Một chuyến bay thật phải có duyệt
   trước khi arm.
6. **Giới hạn số lần tác động và interlock theo trạng thái thật** (pin, GPS, geofence), với miễn trừ
   cho lệnh bảo vệ (RTL, Land, Kill). Nguyên tắc học từ agent_office: **không được chặn lệnh đưa
   thiết bị về trạng thái an toàn.**

### Không nên lấy

| Cơ chế của agent_office | Lý do không lấy |
|---|---|
| Phân loại hành động bằng regex trên lệnh shell | AeroForge không cho model chạy shell. Regex dễ lách, chính agent_office ghi nhận là heuristic |
| Người duyệt sửa nội dung rồi chạy | Phá ràng buộc digest giữa cái được duyệt và cái được chạy. Thay bằng: từ chối và yêu cầu model đề xuất lại |
| Giữ tiến trình chờ duyệt đến khoảng 1 giờ | Giữ lease, GPU và mô phỏng trong lúc chờ. Mục 3 giải quyết tốt hơn |
| Học từ quyết định duyệt | Có thể làm sau. Cần cổng đánh giá riêng để tránh model học cách lách người duyệt |

## 5. Ước lượng công việc nếu triển khai

| Mục | Phạm vi | Ước lượng |
|---|---|---|
| 1. Audit chống sửa | 1 migration, 1 lệnh ops, test sửa/xóa bị chặn, test chuỗi băm | Nhỏ |
| 2. Danh tính người duyệt | API auth, file approver, cột credential, test | Nhỏ đến vừa |
| 3. WAITING_APPROVAL | Worker, control plane, test FSM và test chạy lại | Vừa |
| 4. Quy tắc 2 người | Bảng phiếu, policy loader, test cùng credential bị từ chối | Nhỏ, sau mục 2 |
| 5–6. Phần cứng | Chờ khi có phạm vi UAV thật | Chưa ước lượng |
