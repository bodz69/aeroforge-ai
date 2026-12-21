# Kế hoạch lõi riêng AeroForge Core (không phụ thuộc PX4)

Ngày 2026-12-22. Trạng thái: bản kế hoạch chờ chủ dự án chốt các câu hỏi ở mục 8.

## 1. Mục tiêu

AeroForge có lõi bay riêng. Lõi gồm năm phần:

- đặc tả máy bay;
- bộ tham số riêng;
- mô phỏng vật lý riêng;
- bộ điều khiển bay;
- cơ chế an toàn và trình thực thi nhiệm vụ.

Tất cả đều do AeroForge định nghĩa và sở hữu. AI học trên chính lõi này, và căn cứ chấm điểm là đặc tả của AeroForge chứ
không phải của hãng khác.

PX4 không bị bỏ. Nó lùi xuống làm hai việc:

1. **Bộ chuyển đổi (adapter) tùy chọn:** xuất cấu hình AeroForge ra tham số PX4/ArduPilot cho ai cần.
2. **Thước đo đối chứng:** cùng một nhiệm vụ chạy trên lõi riêng và trên PX4 SITL, so kết quả để chứng minh lõi riêng
   đúng. Đây cũng là đóng góp nghiên cứu cho bài báo 3.

Lõi phải chạy được khi không có PX4. PX4 chỉ còn là một lựa chọn.

## 2. Hiện trạng: cái gì đã là của riêng, cái gì còn mượn

| Thành phần | Hiện tại | Sở hữu |
|---|---|---|
| Lập kế hoạch, kỹ năng, bộ chấm điểm, cổng kiểm định, bộ tự học | AeroForge | riêng |
| Digital twin | Mô hình chất điểm tựa tĩnh (năng lượng, gió, thời gian chặng) | riêng, nhưng quá đơn giản để làm lõi bay |
| Bộ kiểm chứng độc lập | AeroForge | riêng |
| Điều khiển bay, ước lượng trạng thái, chế độ bay, failsafe | PX4 SITL | **mượn** |
| Tham số và thông báo lỗi trước khi cất cánh | PX4 (vừa lấy làm căn cứ cho U8) | **mượn** |
| Giao thức liên lạc | MAVLink/MAVSDK | **mượn** (chuẩn mở) |

Vậy phần cần xây là: lõi bay, bộ tham số riêng và mô phỏng vật lý đủ sâu cho lõi bay.

## 3. Kiến trúc lõi riêng

```
              AeroForge Vehicle Spec (AVS) + Param Registry (AFP)       ← nguồn sự thật duy nhất
                         │
     ┌───────────────────┼─────────────────────────┐
     ▼                   ▼                          ▼
 Lõi bay (core)     Mô phỏng 6 bậc tự do (sim6)  Configurator + AI skills
 estimator          thân cứng, động cơ/cánh quạt   (tham số, rà soát, pre-arm,
 điều khiển tư thế  pin có sụt áp, gió, nhiễu      tinh chỉnh PID, đọc log)
 điều khiển vị trí  cảm biến IMU/GPS/baro/mag
 chế độ bay + failsafe
 trình thực thi nhiệm vụ
     │                   ▲
     └── HAL (lớp phần cứng trừu tượng) ──┘   ← sim6 hôm nay; phần cứng thật chỉ khi chủ dự án quyết định
     │
     ├── Giao thức AeroLink (riêng, có phiên bản) ── tùy chọn cầu nối MAVLink
     └── Adapter xuất ra PX4 / ArduPilot (tùy chọn), PX4 SITL làm đối chứng
```

### 3.1 Đặc tả máy bay (AVS) và bộ tham số riêng (AFP)

**AVS** là tệp JSON có phiên bản, mô tả máy bay:
- khung (quad X, hexa…);
- khối lượng và mô-men quán tính;
- động cơ (KV), cánh quạt (hệ số lực đẩy và mô-men);
- pin (hóa học, số cell, dung lượng, nội trở);
- cảm biến (tần số, nhiễu);
- giới hạn (tốc độ, góc nghiêng, độ cao).

**AFP** là danh mục tham số của AeroForge. Mỗi tham số có:
- tên, kiểu, đơn vị, khoảng hợp lệ, giá trị mặc định;
- mô tả tiếng Việt và tiếng Anh;
- nhóm, và cờ "cần khởi động lại";
- **quan hệ ràng buộc giữa các tham số**, ví dụ ngưỡng pin khẩn cấp < nguy cấp < thấp, hay độ cao quay về > vật cản.

PX4 không có các quan hệ ràng buộc này dưới dạng máy đọc được, AFP thì có. Đây là điểm khác biệt có giá trị nghiên cứu.

AFP được sinh từ một tệp nguồn duy nhất (`contracts/core/params.v1.json`), có mã băm và phiên bản. Mỗi phiên bản đã
phát hành bị khóa.

### 3.2 Mô phỏng 6 bậc tự do `sim6`

- Thân cứng 6 bậc tự do, tích phân RK4 bước cố định (ví dụ 400 Hz), tất định theo seed.
- Động cơ có hằng số thời gian. Lực đẩy và mô-men tỉ lệ với bình phương tốc độ quay.
- Lực cản, gió và gió giật (tận dụng nhiễu OU của twin hiện có).
- Pin có sụt áp theo dòng (mô hình Thevenin 1 RC), nên cạn pin là hiện tượng vật lý thật chứ không còn tuyến tính
  theo thời gian như pin trong PX4 SITL.
- Cảm biến có nhiễu, độ lệch (bias) và độ trễ:
  - IMU 250 Hz;
  - GPS 5–10 Hz, có thể giả lập mất tín hiệu, nhiễu nhảy (glitch) hoặc mất fix;
  - baro, la bàn.
- Tiêm lỗi có kịch bản: hỏng động cơ, la bàn lệch, mất GPS, mất liên lạc, pin yếu. Đây là nguồn bài tập cho AI.

### 3.3 Lõi bay `core`

1. **Ước lượng trạng thái:** bản đầu là bộ lọc bù (complementary) cho tư thế cộng bộ lọc Kalman tuyến tính cho
   vị trí và vận tốc. Về sau nâng lên EKF.
2. **Điều khiển:** vòng tốc độ góc (PID), vòng tư thế (P), vòng vận tốc và vị trí. Bộ trộn động cơ (mixer) lấy từ AVS.
3. **Bộ quản lý chế độ:** DISARMED → ARMED → TAKEOFF → MISSION/NAV → HOLD → RTL → LAND → DISARMED.
   Bảng chuyển trạng thái được khai báo bằng dữ liệu, nên có thể kiểm chứng.
4. **Failsafe:** pin, hàng rào địa lý (geofence), mất RC hoặc liên lạc, mất GPS, EKF xấu. Mỗi failsafe có hành động
   lấy từ AFP. Quy tắc ưu tiên được khai báo rõ.
5. **Kiểm tra trước khi cất cánh:** danh mục kiểm tra và **danh mục thông báo riêng của AeroForge**, mỗi thông báo có
   mã lỗi ổn định, dùng song ngữ Việt–Anh.
6. **Trình thực thi nhiệm vụ:** mục nhiệm vụ riêng gồm TAKEOFF, WAYPOINT, DROP, CHARGE, RTL, LAND.

Ngôn ngữ: lõi tham chiếu viết bằng Python, chạy cùng `sim6`. Nó đúng và kiểm thử được, nhưng chưa phải firmware.
Nếu sau này đưa lên vi điều khiển thì viết lại bằng Rust hoặc C, và dùng chính các bộ test của bản Python làm đặc tả
(mục 8, câu hỏi 1).

### 3.4 Giao thức AeroLink

Bản tin telemetry và lệnh có phiên bản và schema JSON. Nó dùng cho bộ kiểm chứng độc lập, nhật ký và giao diện web.
Cầu nối MAVLink chỉ là tùy chọn.

### 3.5 Configurator riêng

Trang "Cấu hình" chạy trên lõi riêng:
- trình duyệt tham số AFP;
- trình hướng dẫn cài đặt theo AVS;
- hiệu chuẩn cảm biến **trong mô phỏng**;
- thử failsafe trong mô phỏng;
- so sánh cấu hình;
- nhật ký và biểu đồ.

## 4. AI học trên lõi riêng

Mọi kỹ năng chấm điểm theo AFP/AVS và theo hành vi thật của `core` + `sim6`:

| Kỹ năng | Căn cứ chấm | Ghi chú |
|---|---|---|
| `fc_params` → `af_params` | quy tắc ràng buộc AFP; sau đó bay thử trong `sim6` với failsafe kích hoạt | phiên bản PX4 chuyển thành bài tập adapter |
| `param_audit` | bộ kiểm tra ràng buộc AFP | |
| `prearm` | danh mục thông báo riêng của core | |
| `pid_tune` (mới) | đáp ứng bước trong `sim6`: độ vọt lố, thời gian xác lập, dao động | lần đầu AI học thứ có vật lý thật |
| `log_diag` (mới) | log của core + lỗi đã tiêm trong `sim6` (đáp án biết trước) | thay cho telemetry tổng hợp của `diagnose` |
| `failsafe_design` (mới) | chạy kịch bản lỗi trong `sim6`, verifier chấm | |

## 5. Lộ trình và tiêu chí nghiệm thu

| Mốc | Nội dung | Nghiệm thu (bắt buộc có bằng chứng) |
|---|---|---|
| **K0** | AVS + AFP v1 (khoảng 80–120 tham số cốt lõi), bộ kiểm tra ràng buộc, adapter xuất ra PX4 | schema + test; mọi tham số có mô tả song ngữ; ánh xạ PX4 được kiểm tra trên metadata PX4 đã khóa |
| **K1** | `sim6` + mô hình pin sụt áp + cảm biến + tiêm lỗi | hover ổn định với lực đẩy cân bằng giải tích; năng lượng khớp twin hiện tại trong ±10% ở chặng thẳng; tất định theo seed |
| **K2** | `core` v1: estimator, điều khiển, mixer, cất cánh/bay/hạ cánh | nhiệm vụ Takeoff→Navigate→RTL→Land đạt PASS của **verifier độc lập hiện có** trong `sim6`, 20/20 seed, có gió |
| **K3** | Failsafe + kiểm tra trước khi cất cánh + danh mục thông báo riêng | mỗi failsafe có kịch bản tiêm lỗi; verifier xác nhận hành động đúng; test tính chất (property test) cho bảng chuyển trạng thái |
| **K4** | Đối chứng với PX4 SITL | cùng 30 nhiệm vụ: so quỹ đạo, thời gian, năng lượng, hành vi failsafe; công bố cả chỗ lệch |
| **K5** | Chuyển các kỹ năng U8 sang AFP/core; thêm `pid_tune`, `log_diag`, `failsafe_design` | mỗi kỹ năng qua cổng kiểm định 7 điểm, khóa bộ đề, có mức xuất phát GPU |
| **K6** | Configurator riêng trên web (mô phỏng) | chủ dự án thao tác được: xem, sửa, áp dụng tham số có duyệt, thử failsafe |
| **K7** (tùy chọn) | Lõi trên phần cứng thật: chạy chung vòng phần cứng–mô phỏng (HIL) trước, rồi mới bay | **chỉ khi chủ dự án quyết định**; cần quy trình an toàn bay thật riêng |

Ưu tiên: K0 → K1 → K2 là xương sống. K3–K5 mở rộng. K4 và K5 cho ra bài báo 3: "lõi bay mở do AeroForge sở hữu, có
AI học cấu hình và chẩn đoán, đối chứng với PX4".

## 6. Ảnh hưởng tới việc đang làm (U8)

- K1 (sửa cách chia lượt luyện tập) độc lập với PX4, nên giữ nguyên.
- `fc_params`, `param_audit` và `prearm` bản PX4 (U8) được giữ làm **lớp adapter PX4** và đối chứng. Khi K0 xong,
  chúng được chuyển sang AFP như ở mục 4.
- Dữ liệu `contracts/px4/` vẫn có ích: kiểm tra ánh xạ AFP → PX4 và làm đối chứng ở K4.

## 7. Rủi ro

- **Lõi bay là phần mềm an toàn cao.** Bản Python chỉ dùng trong mô phỏng. Không có đường đi ra phần cứng nếu chưa có
  quyết định K7.
- **Độ tin cậy của `sim6` phải được kiểm chứng:** đối chứng với PX4/Gazebo ở K4 và với twin đã hiệu chuẩn ở K1. Nếu
  không, AI sẽ học trên một thế giới sai.
- **Khối lượng lớn**, nên chia nhỏ theo mốc. Mỗi mốc có test và nghiệm thu riêng. Codex viết, Claude kiểm.
- **Tốc độ Python:** mô phỏng 400 Hz bằng Python thuần đủ cho nhiệm vụ vài phút. Nếu chậm thì tối ưu hoặc viết phần lõi
  bằng C/Rust sau.

## 8. Câu hỏi cần chủ dự án chốt

1. **Đích cuối cùng:** chỉ lõi trong mô phỏng cộng AI (K0–K6), hay có ý định đưa lên bo mạch thật (K7, ví dụ dòng
   STM32H7)?
2. **Có giữ khả năng xuất sang PX4/ArduPilot** (adapter) để người dùng PX4 vẫn dùng được không?
3. **Giao thức:** AeroLink riêng kèm cầu MAVLink tùy chọn, hay bỏ hẳn MAVLink?
