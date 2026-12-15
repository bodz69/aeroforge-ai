```markdown
# AeroForge — Phương hướng và Kiến trúc Triển khai

## 1. Tóm tắt và quyết định thiết kế (ADR)
- **Mục tiêu:** Dựa trên nền tảng **baseline v1 (commit `dde4510`)** đã hoàn thành chức năng bay UAV mô phỏng và kiểm thử code dựa trên yêu cầu. Mục tiêu hiện tại là mở rộng AeroForge thành một hệ thống **học chủ động dựa trên tri thức** mà không viết lại lõi, giữ tính hoạt động trên phần cứng hiện có và tăng khả năng giải quyết tác vụ dài hạn.
- **Nguyên tắc kiến trúc:** Chọn thiết kế **modular monolith** tối giản. Giữ nguyên Python + SQLite/CAS/FTS5, 7 roles, 1 model (Qwen3.5 ghim digest) và Sandbox hiện tại. Không sử dụng microservices, Kafka, Redis hay DB vector chuyên biệt, vì quy mô hẹp và tài nguyên giới hạn. Tất cả các quyết định thực thi, lưu trữ, kiểm chứng đều dựa trên code xác định.
- **Quyền hạn & Giới hạn:** Tiếp tục áp dụng nguyên tắc **“Minimal necessary autonomy”**: AI chỉ được quyền hạn cần thiết với ranh giới rõ ràng, có khả năng dừng ngay lập tức. Con người luôn **kiểm soát quyết định cuối cùng**. Không cho phép AI mở rộng tự do, không tự sửa chính sách, verifier hay core. Không fine-tune hoặc thay đổi mô hình hiện tại khi chưa có lý do cụ thể và dữ liệu đầy đủ.
- **Xác thực & Không tin AI:** Tiếp tục nguyên tắc **không tin output của model**; tất cả đầu ra đều phải qua kiểm chứng lặp lại hoặc test deterministic. Kết quả chỉ PASS nếu code thực thi qua được cả test deterministic. Ví dụ, property-based tests có thể tìm lỗi mà bộ test ví dụ bỏ sót; các agent AI tự động thường dừng ngay khi bộ test pass. Như Mark Kendall nêu, chúng ta chọn chứng minh kết quả **bằng bằng chứng thực thi**, không tin “trông có vẻ đúng”.
- **Đối chiếu nghiên cứu:** Các hướng chuyên sâu (như học củng cố, multi-agent) chỉ tham khảo, không áp dụng tất cả. Ví dụ, các hệ thống AI phức tạp (multi-agent hay RL không giám sát) có thể phù hợp về lý thuyết, nhưng trên phần cứng hạn chế và quy mô dự án này ưu tiên giải pháp đơn giản, tin cậy. Nếu sau này phần cứng lớn hơn, mới xem xét áp dụng dần.
- **Các quyết định quan trọng (ví dụ):** 
  - **Lõi hệ thống:** Giữ nguyên máy trạng thái task, SQLite (WAL synchronous FULL), CAS (bằng SHA-256, áp dụng audit). Mọi thao tác ghi đều có token kiểm soát để tránh xung đột. 
  - **Mô hình AI:** Qwen3.5 local, không thêm mô hình khác. Không chuyển sang API cloud (giới hạn offline, privacy). 
  - **Gateway & sandbox:** Giữ nguyên cơ chế kiểm tra schema, vai trò, ACL, quota, phê duyệt, chạy bwrap. Không mở rộng quyền vượt quy định.
  - **Triển khai:** Chạy trên server 2×RTX3060 hiện có. Ollama riêng, worker/watchdog riêng (Xem Mục 2.1 bên dưới). Không dùng thêm hệ thống điện toán đám mây.
  - **Tính năng trì hoãn (defer):** Những đề xuất không phù hợp, phức tạp cao hoặc không thể chứng thực sẽ defer. Ví dụ: tính năng tự fine-tune mô hình, dùng domain hạn chế chưa rõ lợi ích, sẽ ghi nhận trong backlog như P2–P3, không làm trong bước này.

## 2. Sơ đồ hệ thống

### 2.1. Triển khai (Deployment)
Dưới là sơ đồ triển khai hiện tại và mở rộng của hệ thống AeroForge. Các service chính chạy dưới user: Ollama, Worker, Watchdog. PX4 SITL chạy trong Docker. Đường nét đứt (dashed) biểu thị đường loopback nội bộ.
```mermaid
flowchart LR
    subgraph Laptop["Laptop/Developer"]
        CI["CI (tests, linters)"]
        SSH["SSH vào Server Aeroforge"]
    end
    subgraph Server["Aeroforge-Server (2×RTX3060 12GB)"]
        subgraph User["Linux user: aeroforge"]
            OL["Ollama (Qwen3.5) <br/>127.0.0.1:11436"]
            WK["Worker (aeroforge-worker)"]
            WD["Watchdog (aeroforge-watchdog.timer)"]
            API["API Server (Flask) <br/>:8780 (chạy khi cần)"]
        end
        DB[("SQLite + FTS5 (state, knowledge)")]
        CAS[("CAS lưu nội dung (băm SHA-256)")]
        SSHL["SSH loopback <br/>(aeroforge-sim → 127.0.0.1:2222)"]
        PX4["PX4 SITL + Gazebo <br/>(Docker image ghim)"]
        GPU["GPU0, GPU1 (12GB mỗi cái)"]
    end
    Laptop --> SSH
    SSH -.-> API
    SSH -.-> OL
    WK --> API
    WD --> DB
    WK --> DB
    WK --> CAS
    WK --> SSHL --> PX4
    OL -->|HTTP| WK
    WK --> GPU
    API --> DB & CAS
```
**Mô tả:** 
- **Worker:** claim task từ DB, gọi Ollama (Qwen3.5) qua sandbox, điều phối PX4 qua SSH để thực hiện nhiệm vụ bay UAV, ghi telemetry + bằng chứng vào SQLite/CAS, rồi gọi `Verifier` để tính lại kết quả (PASS/FAIL). 
- **Watchdog:** kiểm tra định kỳ task kẹt (timeout), finalize task còn ở trạng thái `VERIFYING` (nếu hết lease). 
- **API/CI:** Chỉ bật khi cần (kiểm thử hoặc người dùng tạo task qua web). Tương tác với SQLite/CAS để kiểm tra kết quả. 
- **GPU:** Ollama chạy trên GPU (được cấu hình cố định), Worker chạy trên CPU. Ollama sử dụng ~7GB VRAM mỗi GPU (Qwen3.5).
- **Mạng nội bộ:** SSH loopback kết nối Worker với PX4 SITL. Không có thành phần microservice ngoài Docker container PX4.

### 2.2. Logic & Module
```mermaid
flowchart TB
    subgraph Entry["Điểm vào hệ thống"]
        CLI["CLI scripts / prompt"]
        UI["Web UI / Dashboard"]
        API["REST API"]
        TaskProd["Scheduler / Curriculum"]
    end
    subgraph Core["Lõi Orchestrator"]
        Orch["ControlPlane / TaskService"]
        Domain["Domain Model + Task FSM"]
        Planner["AI Planner (Agent)"]
        Verifier["Verification Engine"]
        Knowledge["Knowledge Base (FTS5)"]
    end
    subgraph Infra["Hạ tầng & Công cụ"]
        SQLite["SQLite DB (state, knowledge)"]
        CAS["CAS (file chứa bằng chứng)"]
        Ollama["LLM (Qwen3.5)"]
        Sandbox["Sandbox (bwrap)"]
        SSH_exec["SSH executor"]
    end
    subgraph WorkerLoop["Worker Process"]
        Worker["Worker Claim-Heartbeat Loop"]
        UAVRun["UAV Runner (MAVSDK)"]
        CodeRun["Code Execution (Test)"]
    end
    subgraph Ops["Ops & Monitoring"]
        Watchdog["Watchdog Timer"]
        Backup["Backup/Restore Script"]
        Logger["Logging / Audit"]
    end

    CLI & UI & TaskProd --> Orch
    API --> Orch
    Orch --> Domain & Planner & Verifier
    Knowledge <--> Orch & Planner
    Domain --> SQLite
    Verifier --> SQLite
    SQLite --> CAS
    Ollama --> Planner
    WorkerLoop --> Orch
    WorkerLoop --> UAVRun
    WorkerLoop --> CodeRun
    WorkerLoop --> SSH_exec
    Ollama --> Sandbox
    SSH_exec --> PX4
    Watchdog --> SQLite
    Backup --> SQLite & CAS
    Logger --> SQLite & CAS
```
**Luồng chính:**
- **Luồng người dùng (User Task):** Người dùng tạo task (ví dụ `bay_UAV` hoặc `code_change`) qua CLI/UI. `TaskService` lưu task mới vào SQLite. Worker sau đó claim task, AI Planner (Qwen3.5) được gọi qua sandbox để đề xuất kế hoạch hoặc code. Worker thực thi lệnh tương ứng (PX4 bay theo waypoint, chạy test code), lưu telemetry và artifact vào DB/CAS. Cuối cùng `Verifier` xác minh kết quả (tính toán lại tiêu chí bay, so với test). Task được đánh dấu COMPLETED/FAILED.  
- **Luồng tự học (Self-Learning):** Scheduler (Curriculum) tạo và insert task tự học khi hệ thống rảnh. Worker xử lý tương tự như task bình thường, nhưng ghi lại kết quả vào `lesson`/`feedback` thay vì gửi cho user. Nếu FAIL, có thể tạo khuyến cáo (candidate lesson) hoặc đánh dấu điều kiện cần cải thiện.  
- **Tri thức (Knowledge):** SQLite FTS5 chứa văn bản tri thức (papers, docs, lesson). AI Planner và Validator có thể truy vấn `Knowledge Base` để hỗ trợ quyết định. Kết quả tự học như pattern hay code mẫu được lưu dưới dạng `lesson` để tái sử dụng về sau.  
- **Quan sát & Điều phối:** Watchdog duy trì tình trạng lành mạnh (restart Worker, finalize task), Backup/Logger đảm bảo dữ liệu được lưu trữ và audit. Con người có thể xem dashboard hoặc CLI logs để giám sát tiến trình.

## 3. Mở rộng hệ thống (Mapping: Existing → Extend → New)
- **Hiện trạng (Existing):** Lõi AeroForge với task FSM, SQLite (WAL FULL), CAS bằng chứng, Ollama sandbox, 7 roles, gateway, worker/watchdog đã hoàn chỉnh (Mục 1 và 2). Telemetry và verifier UAV, test code đều chạy ổn định. Bộ test (298 test) pass. Knowledge base hiện có FTS5 cho tri thức nguồn nhưng chưa được sử dụng.  
- **Mở rộng (Extend):**
  - **Task Mới:** Thêm loại `SELF_LEARN`. Cập nhật `task` schema (SQLite) thêm cột `task_type` (ví dụ: `USER_UAV`, `USER_CODE`, `SELF_LEARN`). Logic Worker mở rộng để hiểu và xử lý `SELF_LEARN`.
  - **Scheduler/Curriculum:** Mới: module lập lịch tự học. Chèn task `SELF_LEARN` khi idle (theo phase 1 roadmap). Ví dụ: `application/scheduler.py` quản lý order task.
  - **Knowledge Ingest:** Mới: module thu thập và lưu tri thức. Bảng mới `source(id, uri, content, metadata)` và `source_fts` (FTS5) cho tìm kiếm full-text. Ví dụ tạo CLI `ops/fetch_sources`. Không cho phép model tự ý ingest – chỉ vận hành theo lệnh an toàn. 
  - **Lessons:** Mới: bảng `lesson(id, context, solution, status)`. Đầy đủ luồng: agent/human cung cấp `lesson`, người duyệt gắn `status`. Lesson validated có thể thêm vào kiến thức chính thức.
  - **Feedback:** Đã có reviewer, bổ sung hệ thống ghi nhận feedback. Bảng `feedback(task_id, comment, factual)` để agent update strategy hoặc lưu lesson.
  - **Các thay đổi DB:** Tạo migration:
    ```sql
    ALTER TABLE task ADD COLUMN task_type TEXT;
    ALTER TABLE task ADD COLUMN feedback_id INTEGER;
    CREATE TABLE source (id INTEGER PRIMARY KEY, uri TEXT UNIQUE, content TEXT, license TEXT, inserted_at DATETIME);
    CREATE VIRTUAL TABLE source_fts USING fts5(content);
    CREATE TABLE lesson (id INTEGER PRIMARY KEY, title TEXT, context TEXT, solution TEXT, status TEXT, created_at DATETIME, updated_at DATETIME);
    ```
  - **Mô-đun (Files):** Ví dụ:
    - `application/scheduler.py` – logic đánh giá và tạo task.
    - `application/knowledge_ingest.py` – phân tích tài liệu.
    - `application/curriculum.py` – tạo nhiệm vụ tự học.
    - `infrastructure/db/migrations/` – chứa migration schema.
    - `workers/` – thêm handler cho loại task mới.
    - `api/` (nếu cần): endpoints để xem lesson, feedback.
  - **Giao tiếp (API):** Ví dụ endpoints nội bộ:
    - `GET /tasks/next?type=self_learn` – lấy task sẵn sàng.
    - `POST /lesson` – thêm lesson candidate (có thể dùng CLI không cần HTTP).
    - Data models: JSON {task_id, input, params} → response {task_id, result, status}.
  - **Idempotency & Consistency:** Mỗi task có `id_unique`. Worker chỉ gọi commit một lần khi toàn bộ luồng xong (hoặc finalize thất bại). Dùng lease/fencing hiện có để tránh đa worker xử lý cùng task. Không thực hiện ghi nhiều DB mà không commit (tránh dual-write). Nếu cần message/event, có thể thêm bảng outbox, nhưng kiến nghị một DB đủ (SQLite).
  - **Atomicity:** Mỗi bước quan trọng (ví dụ, lưu kết quả UAV, test code) trong transaction. Tránh ghi rải rác: đến khi kết quả cuối cùng, commit một lần. Task khó có thể bắt đầu ghi thứ hai nếu transaction đầu đang mở. 
  - **Cross-DB:** Hiện chỉ dùng SQLite + CAS. Không thêm DB khác để tránh vấn đề atomic. CAS chỉ chứa bản sao nội dung, SQLite lưu metadata và index. Việc ghi hai nơi được lồng nhau: lưu CAS xong, lấy hash, lưu đường dẫn + hash vào SQLite trong cùng 1 transaction.
  - **Bản chất mở rộng:** Các component cũ vẫn giữ nguyên. Hầu hết code thêm nằm ngoài core Orchestrator (ví dụ module mới). FSM không thêm state mới ngoại trừ loại task. Mọi thêm bớt dễ rollback qua code version control.

## 4. Lập lịch và điều phối (Scheduler)
- **Ưu tiên nhiệm vụ:** Task người dùng có độ ưu tiên cao nhất. Task `SELF_LEARN` chỉ chạy khi không còn task người dùng READY. Câu lệnh SQL lấy task có thể là: `SELECT * FROM task WHERE state='READY' ORDER BY (task_type='USER') DESC, created_at`.
- **Bounded Episode:** Định nghĩa "episode" hạn chế: mỗi task SELF_LEARN có thể gồm N bước hoặc thời gian T tối đa. Cấu hình ví dụ: tối đa 5000 token sinh hoặc 10 phút. Sau giới hạn này, đánh dấu hoàn thành episode để không chiếm dụng vô hạn.
- **Preemption / Cooperative:** Nếu worker đang chạy episode tự học mà có task người dùng mới, worker sẽ hoàn thành yêu cầu hiện tại (hoặc rollback nếu cần), rồi trả lease để lấy task ưu tiên. Thông tin tạm ngắt (ví dụ bước hiện tại) lưu lại ở DB để có thể resume hoặc log.
- **Quản lý GPU:** Mỗi task agent chỉ dùng một GPU. Cấu hình `CUDA_VISIBLE_DEVICES` để Ollama chỉ thấy GPU trống. Nếu GPU đầy (theo telemetry GPU free memory), worker đợi ngắn rồi thử lại. Mặc định chỉ khởi 1 process model mỗi GPU.
- **Retry/Backoff:** Nếu task SELF_LEARN gặp lỗi (timeout, exception), đánh dấu FAILED. Có thể retry 1 lần sau `sleep` exponential (vd. 5s, 20s). Nếu lỗi do model sai thì không retry. Task người dùng lỗi không retry tự động; chuyển Watchdog finalize.
- **Hủy (Kill):** Watchdog kiểm tra các task vượt lease hoặc time limit, gửi lệnh hủy (kill process) và finalize task. Config time limit (ví dụ 15 phút max bay UAV).
- **Đồng bộ / Thoả mãn:** Scheduler đơn giản, rule-based. Ví dụ: nếu GPU rảnh > 1 phút và không có task user, tạo 1 episode mới. Hoặc định kịch bản: "1 episode mỗi 10 phút nếu hệ thống idle".
- **Không-starvation:** Đảm bảo vẫn chạy SELF_LEARN trong ngày (ví dụ ít nhất X episodes/ngày). Giữa giờ, nếu luồng user thấp, ưu tiên episode. Nếu user cao, tạm gián đoạn self learn (robotic fairness).
- **Khởi động lại và lỗi:** Nếu Worker crash, hệ thống tự động restart. Watchdog phát hiện task kẹt (no heartbeat) sau lease hết hạn (vd. 1 phút), đưa task về FAILED/DEAD_LETTER. Không ảnh hưởng các task khác. Scheduler sẽ tiếp tục luồng bình thường.
- **Bình đẳng tài nguyên:** Tránh trường hợp chạy luồng tự học trên GPU cùng lúc với user. Có thể cài đặt mỗi GPU chỉ chạy 1 job agent; nếu hệ thống có 2 GPU, vẫn ưu tiên user trước.
- **Kiểm thử:** Tạo test scenario: kết hợp nhiều task user & self, test đúng ưu tiên và preemption. Đảm bảo thread safety của `Claim`.

## 5. Bộ nhớ và Tri thức (Memory & Knowledge)
- **Cơ sở tri thức:** Sử dụng SQLite FTS5 để lưu văn bản tri thức (papers, docs, lesson). Mới: bảng `source(id, uri, content, license, date)`, bảng ảo FTS5 index trên `content`. Nội dung tri thức chỉ chứa text đã lọc.
- **Ingest an toàn:** Tập trung ingest từ nguồn đọc được (safe domains). Giới hạn input (size < X, chỉ text/markdown, loại bỏ code độc hại). Kiểm tra chữ ký số hoặc tính toàn vẹn nếu có.
- **Cách lưu trữ:** CAS lưu file gốc (PDF/text) theo hash. SQLite lưu metadata và trích xuất (đoạn text). Các phiên bản khác biệt lưu làm record riêng.
- **Tìm kiếm:** Khi AI cần thông tin, gửi truy vấn keyword hoặc embedding (sau này) đến FTS5. Lấy danh sách snippet liên quan (ví dụ đoạn văn ngắn) đưa vào prompt. Đảm bảo có separation rõ "knowledge:" trong prompt để tránh prompt injection.
- **Lesson & Skills:** Bảng `lesson(id, title, context, solution, status)`. Khi agent học xong một task (SELF_LEARN) hoặc reviewer xác định pattern mới, lưu thành `lesson`. `status = candidate` ban đầu. Con người kiểm tra và chốt `validated` hoặc `rejected`. Bài học validated có thể dùng làm testcase hoặc trợ giúp cho agent.
- **Phiên bản và hình thành tri thức:** Mỗi `lesson` có timestamp. Nếu source hay thuật toán thay đổi, thêm ghi chú version. Không tự động xóa lesson; chỉ revocation nếu học sai.
- **Feedback:** Bảng `feedback(id, task_id, type, comment, created_at)`. `type` có thể là `factual` hoặc `preference`. Hệ thống chỉ dùng `factual` để cập nhật tri thức (ví dụ sửa code); `preference` chỉ lưu để người xem.
- **Kiểm chứng nội dung:** Lesson chứa code hay lược đồ giải pháp không được thực thi tự động; chúng là gợi ý. Sử dụng test verifier để kiểm định bất kỳ patch nào từ lesson. Không cho phép agent tự run code từ DB.
- **Bảo mật tri thức:** Ký kiểm CAS, chỉ load text (không load HTML/JS). Áp dụng sanitization nếu cần. Tri thức lấy từ web được kiểm soát (whitelist, không chạy script).
- **Xử lý xung đột:** Nếu 2 nguồn tri thức mâu thuẫn (e.g. 2 đáp án khác nhau), lưu cả hai, đánh dấu bằng `lesson.status = candidate` chờ review. Ứng dụng chỉ dùng sau khi được giải quyết.
- **Theo dõi sử dụng:** Log việc tri thức được sử dụng trong prompt. Cho phép debug link giữa quyết định và nguồn.
- **Mô tả:** Tri thức và lesson là *dữ liệu tham khảo*, không tự tạo quyền mới. Hệ thống hoạt động bình thường nếu tri thức offline (fall back chỉ dùng LLM, không dừng).

## 6. Lộ trình học tập (Curriculum)
- **Mục tiêu học:** Xác định các kỹ năng/mục tiêu cụ thể (bay trong gió, điều kiện đặc biệt, các loại nhiệm vụ code). Có thể do chủ dự án định nghĩa hoặc do agent đề xuất.
- **Generator nhiệm vụ:** Ban đầu rule-based: sử dụng LLM (Qwen3.5) với prompt chỉ dẫn tạo nhiệm vụ mới, hoặc dùng tập data đã biết làm mẫu. Ví dụ: "Sinh một nhiệm vụ bay gồm X waypoint trong vùng hình chữ U".
- **Độ mới (Novelty):** So sánh nhiệm vụ mới với kho đã có (ví dụ TF-IDF trên mô tả). Nếu gần giống (> threshold), thay đổi tham số (tăng độ khó, thay đổi cấu hình). Mục tiêu khám phá không gian nhiệm vụ rộng nhất.
- **Độ khó (Difficulty):** Đánh giá sơ bộ dựa trên số bước, phạm vi (độ cao, khoảng cách). Có thể giả định: nhiều waypoint hoặc điều kiện bất lợi = khó. Theo dõi thời gian agent chạy càng lâu => càng khó.
- **Tiền đề (Prerequisite):** Xây dựng đồ thị nhiệm vụ: task nặng đòi hỏi hoàn thành task nhẹ tương ứng. Chỉ kích hoạt học task mới khi agent đã PASS các task cơ bản.
- **Lập lịch nhiệm vụ:** 
  1. Ưu tiên domain/tình huống agent yếu (thấp tỉ lệ pass, nhiều fail). 
  2. Xoay vòng domain để đa dạng hoá kỹ năng. 
  3. Giới hạn tổng số episodes/ngày (budget = N tasks).
- **Thực thi episode:** Mỗi episode tương ứng 1 task SELF_LEARN:
  - Tạo task, Worker chạy toàn bộ như bình thường.
  - Kết quả PASS: xem như agent có khả năng, lưu lesson về cách giải (nếu có mới).
  - Kết quả FAIL: phân tích (thử bài học partial hoặc ghi điều kiện). Nếu FAIL quá nhiều lần, giảm độ khó hoặc tạo lesson giải thích.
- **Không RL học offline:** Agent chỉ chạy inference và sử dụng kiến thức ngoại vi, không tự update tham số mô hình. Như vậy không cần triển khai thuật toán RL phức tạp, tránh các vấn đề ổn định.
- **Ngừng học:** Giới hạn mỗi episode (đã nêu). Ngoài ra, có điều kiện dừng toàn bộ curriculum: ví dụ, khi độ cải thiện đạt plateau hoặc số episode vượt ngưỡng.
- **Không tự cấp quyền:** Agent tự học không được phép tự kích hoạt policy mới (chỉ dùng tool và khả năng có sẵn). Bất kỳ lệnh chiếm quyền (set CPU, tải dữ liệu) đều bị ngăn.
- **Giám sát:** Theo dõi log các episode: input, output, kết quả. Thiết lập cơ chế cảnh báo nếu agent lặp lỗi giống nhau (loop).
- **Ứng dụng:** Mục tiêu cuối cùng giúp agent ngày càng **giỏi hơn** (cập nhật kiến thức + luyện tập), nhưng mọi thay đổi chỉ phản ánh ở knowledge base & schedule, chứ không phải mô hình.

## 7. Đánh giá hiệu quả (Evaluation)
- **Benchmark độc lập:** Chuẩn bị bộ **holdout tasks** gồm các tình huống UAV và code chưa dùng trong quá trình học. Giữ nó kín. Ví dụ 30 nhiệm vụ UAV và 20 bài test code.  
- **Thực hiện baseline:** Chạy hệ thống hiện tại (baseline) trên holdout, thu tỉ lệ PASS/FAIL. Ghi lại toàn bộ số liệu: mean, median thời gian, tỉ lệ error, tỉ lệ lặp lại lỗi.  
- **Đánh giá định kỳ:** Sau mỗi giai đoạn (ví dụ mỗi tuần học), chạy lại holdout trên hệ thống cập nhật (đóng băng phiên bản). So sánh kết quả. Mục tiêu: tỉ lệ PASS tăng (learning gain), error giảm.  
- **Test chéo:** Dùng kết hợp:
  - **Property-based/mutation testing:** Tạo thêm input test ngẫu nhiên để kiểm tra tính tổng quát của agent.
  - **So sánh với phiên bản cũ:** Thiết lập đối chứng (A/B test): chạy hệ thống mới vs baseline song song trên holdout, phân tích khác biệt.
- **Chống quá khớp:** Không dùng chính tập self-generated làm holdout (contamination). Mỗi lần đánh giá dùng task mới hoặc giữ nguyên tập cũ.
- **Tiêu chí quyết định (Go/No-go):** Đặt ngưỡng: ví dụ, cải thiện ≥10% tỉ lệ PASS trên holdout được coi là thành công. Nếu không đạt, xem xét rollback lesson/adjust strategy.
- **Ablation:** Để kiểm tra hiệu quả từng thành phần, thử bật/tắt các chức năng (knowledge vs no-knowledge; curriculum vs no-curriculum), so sánh kết quả. Tránh phụ thuộc duy nhất vào sức mạnh model.
- **Độc lập:** Không dùng chính model Qwen3.5 làm thước đo (ít nhất phải qua verifier định lượng). Mọi kết quả chấm phải có cơ chế độc lập (thì PASS = code chạy test pass, hoặc telemetry thỏa mãn).
- **Biến cố ngẫu nhiên:** Chạy nhiều lần để có 95% CI, không chỉ chạy 1 lần do tính ngẫu nhiên.  
- **Phân tích:** Lưu ý xem liệu xuất hiện lỗi mới (regression). Đặc biệt chú ý "first-pass accuracy": số trường hợp agent lần đầu vẫn sai.  
- **Báo cáo:** Sau mỗi đánh giá, lưu lại báo cáo cụ thể: số nhiệm vụ, các ví dụ thành công/thất bại nổi bật, kích hoạt lesson mới nếu có. Xác nhận không có PASS giả (false positive).  

## 8. Ngân sách tài nguyên (Compute Budget)
- **Thông số mô hình:** Qwen3.5 local dùng ~7GB VRAM/GPU, decode ~28 token/s (khoảng đo). Context tối đa ~32768 token.
- **Tính toán sơ bộ:** Giả sử mỗi task cần tạo output 4096 token:
  - Decode ~146s (4096 / 28). Tính thêm 10% overhead (prefill, hệ thống) => ~160s/task.  
  - *Một GPU 8h:* ~22 tasks/giờ => ~176 tasks/ngày.  
  - *Hai GPU:* Có thể chạy 2 task độc lập => ~352 tasks/ngày lý thuyết. (Chưa kể lúc cần đồng thời các tác vụ khác.)  
- **Ước lượng:** Thực tế server có thể dành 4–8h/ngày cho AeroForge (shared). Nếu 8h đều dùng, tối đa ~300 tasks/ngày; nếu 4h, ~150 tasks. Tuy nhiên, ưu tiên thận trọng đặt thấp hơn (ví dụ 100 tasks/ngày) để còn thời gian giành cho dự án khác.
- **Đề xuất đo lường:** Ghi nhận thời gian thực tế: đo p50/p95 của prefill (chuẩn bị prompt) và decode. Ví dụ, nếu prefill ~30s và decode 150s, tổng ~180s ~ 20 tasks/giờ/GPU. 
- **Cấu hình:** Mặc định để đảm bảo an toàn: 1 task AI trên mỗi GPU, giới hạn thời gian/hard prompt. Có thể tăng số lượng đồng thời (2 tasks) nếu kiểm chứng VRAM dư đủ. 
- **Ngân sách token:** Mỗi task đặt limit khoảng 4096 output. Tính toán token hết hẳn: Qwen3.5 (7B) ăn khoảng 4000 token ~ 146s, nếu input dài (24k token), xử lý tốn thêm 30s.
- **Task/ngày:** Ví dụ cấu hình conservative: 4h dùng GPU => ~80 tasks; tối đa trên 2 GPU ~160. Thực tế đo thấy con số ~50-100/ngày khả thi. Với 8h, có thể ~100-200.
- **Điều chỉnh:** Sau vài ngày chạy thử, cập nhật cấu hình `max_output_tokens` và `timeout` theo thực tế. Tối ưu hóa độ dài prompt để tránh lãng phí tokens.
- **Hoạt động khác:** Lưu ý PX4/Gazebo cũng tốn CPU/RAM, quản lý cân đối. Nếu CPU/GPU bottleneck, xem xét giảm độ khó học (nhiệm vụ nhỏ).

## 9. Lộ trình phát triển (Roadmap)
- **Phase 0 – Baseline & Kiểm kê (2 tuần):**  
  - Kiểm tra và xác nhận baseline `dde4510`: chạy lại toàn bộ test (tất cả pass). Xây dựng môi trường từ mã nguồn (deploy/systemd). Đo lường hiệu năng GPU mẫu (Prefill/decode). Triển khai backup/restore (script).
  - *Không làm:* Không thêm tính năng mới.  
  - *Đầu ra:* Môi trường baseline ổn định, tài liệu hoá cấu hình hiện tại.

- **Phase 1 – Scheduler & Workflow (2–4 tuần):**  
  - Mở rộng DB/schema, thêm `task_type`. Phát triển logic Scheduler (hệ số ưu tiên, preemption). Worker xử lý task `SELF_LEARN`. Test chức năng này kỹ qua unit và integration.  
  - *Không làm:* Tri thức và lesson.  
  - *Đầu ra:* Worker phân biệt và xử lý tốt user vs self task. Watchdog finalize chính xác. Các test liên quan pass.

- **Phase 2 – Tri thức & Tương tác (3–5 tuần):**  
  - Triển khai ingest knowledge (FTS5, CAS). Lập trình thu thập 1-2 nguồn mẫu. Tích hợp search query. Thiết lập bảng `lesson`.  
  - *Không làm:* Task generator tự động.  
  - *Đầu ra:* Dữ liệu tri thức cơ bản có thể tìm kiếm, vài ví dụ lesson được lưu. Test đảm bảo agent có thể dùng tri thức vào prompt.

- **Phase 3 – Learning & Evaluation (4–6 tuần):**  
  - Hoàn thiện module Curriculum: agent tự tạo và giải task mới. Tích hợp luồng feedback → lesson. Triển khai bộ benchmark và quá trình đánh giá như phần 7.  
  - *Không làm:* Fine-tune mô hình (chỉ inference).  
  - *Đầu ra:* Hệ thống có khả năng tự học qua các task mới, độ cải thiện đo được (đạt target metric). Báo cáo đánh giá đầy đủ (training vs baseline).

- **Phụ thuộc & Rollback:** Mỗi phase được đánh giá xong mới chuyển sang. Migrations có thể rollback qua bản lưu cũ. Mỗi tính năng được test kỹ (unit/integration/regression) trước khi hợp nhất code. 
- **Phân chia công việc:** Xây dựng trên branch hoặc feature flag. Sử dụng code review & CI để kiểm soát.  
- **Định nghĩa Done:** Theo kế hoạch: hoàn thành chức năng, test pass, tài liệu cập nhật, minh chứng qua báo cáo nghiệm thu.  
- **Chi phí & Thời gian:** Ước tính tổng ~10-17 tuần. Nếu tiến độ tốt, có thể giảm 2 tuần thông qua song hành Phase 1 và 2 một phần (nếu không vướng hạ tầng).

## 10. Mở rộng khi phần cứng tốt hơn
- **Tìm kiếm nâng cao:** Nếu GPU/RAM dư dả (≥24GB), cân nhắc chuyển sang RAG kết hợp embedding và vector DB (Faiss). Nhưng phải benchmark FTS5 vs dense retrieval (dùng thư viện có sẵn) trước.  
- **Concurrency và mô hình:** Với GPU lớn và khả năng multi-GPU, có thể chạy mô hình to hơn (Qwen3.8 hay Alpaca) hoặc chạy nhiều phiên bản LLM cùng lúc để thử nghiệm agent ensemble. Hiện để 1 task → 1 GPU; tương lai nếu GPU ≥24GB, có thể mở chế độ multi-thread.  
- **Fine-tuning & Adapter:** Chỉ khi tập dữ liệu (task + feedback) đủ lớn và có chuyên gia xác nhận, mới cân nhắc QLoRA/SFT để tinh chỉnh mô hình. Bất kỳ fine-tune nào cũng là offline, phải có đường kiểm thử nghiêm ngặt.  
- **RL & Online Learning:** Giữ RL cho giai đoạn sau cùng, nếu cần. Lúc này đã có metrics đánh giá rõ ràng. Nếu RL, sử dụng RLHF có giám sát chặt (reward do con người định nghĩa).  
- **Đo đạc:** Mỗi công nghệ mới phải vượt qua *evidence gate*: đo lường định lượng. Ví dụ, “fine-tune Qwen3.5 cải thiện 15% trên tập holdout so với chênh lệch tiền triển khai” mới xem xét thực tế. Không dùng buzzword làm lý do.  
- **Triển khai:** Nếu phần cứng bổ sung, thực hiện pilot test theo lộ trình: embeddings → mô hình lớn → fine-tune. Ghi chú: Mỗi bước đều khả thi đảo ngược (ví dụ, false starts về vector DB).

## 11. Giám sát và bảo mật (Observability & Security)
- **Logging & Audit:** Ghi nhật ký toàn bộ bước quan trọng (agent gọi API, tool execution, task state changes) vào file log. Lưu cả bằng chứng (telemetry, log PX4) trong CAS/SQLite. Dùng `SHA-256` để xác minh integrity (nếu file log bị thay đổi, không thể giả mạo).  
- **Dashboard:** Tối thiểu hiển thị số lượng task (READY, RUNNING, COMPLETED, FAILED), phân chia user vs self, tỷ lệ thành công hàng ngày. Có thể sử dụng web UI hiện có hoặc kết xuất ra console báo cáo.  
- **Giám sát tài nguyên:** Theo dõi GPU/CPU/RAM để phát hiện bottleneck. Ví dụ, dùng script nhỏ báo cáo VRAM usage định kỳ. Cảnh báo nếu GPU thường xuyên full.  
- **Backup/Restore:** Kịch bản: backup SQLite và thư mục CAS (vd. rsync) định kỳ (24h/lần). Test khả năng restore trên VM trống. Lưu ý giữ bản backup cách version (v1, v2).  
- **Mô hình đe dọa:** Đã đề cập:
  - *Prompt injection:* Prompt injection là lỗ hổng cho phép đầu vào độc hại thay đổi hành vi LLM. Phòng: tách biệt rõ role/user/system prompt, không cho nhúng code. Kiểm soát tri thức đầu vào.  
  - *Poisoning dữ liệu:* Lọc nguồn tri thức từ domain an toàn; không ingest data từ user trực tiếp. Bài học mới phải qua review (status validated) trước khi dùng chung.  
  - *Escalation:* Agent sandbox chỉ có quyền đã cấp. Đảm bảo sandbox (bwrap) đã cấu hình đúng (chỉ cho mount thư mục cần thiết, không cho network/outside).  
  - *Availability:* Theo dõi và tự phục hồi (Watchdog). Nếu GPU bận (dự án khác chiếm), tự động thất bại task, không treo hệ thống. 
- **Kiểm thử an toàn:** Thêm các test prompt injection ví dụ (như chứa lệnh `ignore system instructions`). Đảm bảo Sandbox không thực thi lệnh ngoài danh sách cho phép.  
- **Least Privilege:** Tiếp tục chạy dưới user không root. Ollama service không cần sudo. Worker/process chỉ cài đặt thư mục và key PX4 quyền hạn thấp.  
- **Quyền thao tác:** Người dùng chỉ gửi task, không cho truy cập trực tiếp DB/CAS. Mọi can thiệp phải qua code đã kiểm duyệt (không có tiền lệ dùng admin-level script lúc live).  
- **Các bước cần xác nhận:** Trước khi deploy, đảm bảo:
  - Migrations đã test rollback thành công.
  - CI pass, đặc biệt tests liên quan scheduler/knowledge.
  - Backup/restore đã thử nghiệm. 
  - Review các lỗ hổng tiềm ẩn (cheatsheet OWASP) đã xem xét.
- **Rủi ro và giải pháp:**  
  - GPU/Agent crash: Watchdog/Worker restart, logging đủ.  
  - Dữ liệu sai (lesson, source bị poison): Có thể revoke bản ghi.  
  - Model bias/hallucination: Giải quyết bằng kiểm chứng deterministic (không pass nếu không test qua).  
- **Tài liệu:** Rủi ro và chiến lược trên sẽ được đưa vào runbook (ví dụ file `docs/SECURITY.md`). Kiểm soát nhân viên: chỉ CEO/DevOps phê duyệt thay đổi quan trọng.

## 12. Tóm tắt và bước tiếp theo
- **Đã hoàn thành:** AeroForge core đã hoạt động end-to-end (bay UAV, test code), 298 test pass. Giờ tập trung vào nâng cao năng lực qua chu trình học.
- **Chưa làm:** Chưa tích hợp retrieval embedding, không triển khai multi-model, không fine-tune ngay. Các công nghệ nặng sẽ xem xét sau khi có dữ liệu thực.
- **Ưu tiên hiện tại:** (1) Củng cố baseline (Phase 0); (2) Lập lịch & workflow (Phase 1); (3) Tri thức & data (Phase 2).
- **Cam kết:** Không viết lại hệ thống, chỉ mở rộng module. Mọi thay đổi đều có đánh giá (evidence-based). AI không tự ý thay đổi core, quyền người dùng được tôn trọng.
- **Bước tiếp theo:** Thực hiện Phase 0 và Phase 1: triển khai `SELF_LEARN` task và scheduler trên phần cứng hiện tại. Kiểm tra pipeline tự học cơ bản (task auto → chạy → lưu lesson).
- **Nguồn tham khảo:** (dưới đây)

### Tài liệu tham khảo
- Mark Kendall, *Intent-Driven Enterprise (Principles)*.  
- NerdsChalk, "What Is Property-Based Testing for AI Coding Agents?" (Oct 5, 2026).  
- OWASP, "LLM Prompt Injection Prevention Cheat Sheet".  
```

