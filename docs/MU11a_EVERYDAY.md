# MU11a · Cùng nhiệm vụ, lời hỏi đời thường

Codex viết bộ sinh, công cụ, kiểm thử và các mẫu câu tiếng Việt, tiếng Anh cho phần 5 của
[kỳ thi Master UAV](MASTER_UAV_PLAN.md). Các mẫu được viết trực tiếp trong
`contracts/skills/everyday/`, không gọi mô hình hay dịch vụ sinh câu. Ngưỡng của phần 5 là
thấp hơn phần 1 tối đa 10 điểm phần trăm. Công cụ này chỉ tạo dữ liệu, không đo điểm mô hình.

## Xem đề luyện

Từ thư mục gốc, chạy `python scripts/everyday_bank.py sample plan 8 --seed 11`.
Mỗi dòng là một bài JSON của tập `train`. Có thể bỏ `--seed` để dùng 11. Lệnh này không ghi tệp.
Trong Python, `rewrite(row, rng, split)` trả về bản mới cùng tập, giữ nguyên `input`,
`reference`, ngôn ngữ, nhóm bài và yêu cầu từ chối. Câu mới có `task_id` mới.
`everyday.template` là chỉ số từ 0 trong danh sách theo kỹ năng, ngôn ngữ và tập.
Hai bài về sạc và giao hàng dùng danh sách riêng cho yêu cầu cố tình đi qua vùng cấm.

Bộ sinh lấy thông số từ các bộ lấy mẫu vật lý và bỏ qua bước chọn câu cũ. Với `plan`,
`input` vẫn là đối tượng rỗng. Bộ sinh dùng hàm dựng đường của đề gốc, sau đó lấy lại
hướng, chiều dài cạnh, độ cao và tốc độ để đặt câu. Không đưa tọa độ đỉnh tính ra vào đề.
Với các kỹ năng còn lại, phần dữ liệu có cấu trúc vẫn đi kèm câu hỏi. Khi chạy thi, chỉ gửi
thông điệp do kỹ năng dựng. Không gửi cả dòng chứa đáp án hoặc nhãn.

## Nhiễu và đổi đơn vị

Mỗi dòng ghi một hoặc hai tên trong `everyday.disturbances`. Trong mỗi nhóm mười bài,
mỗi loại xuất hiện một lần riêng và hai lần ghép. Phần dư được chia đều nhất có thể.
Bộ sinh chia đều hai ngôn ngữ trong từng nhóm bài với chênh lệch tối đa một câu.

- `no_marks` bỏ dấu tiếng Việt hoặc chuyển sang chữ thường và bỏ dấu câu tiếng Anh.
  Đơn vị có dấu chia được viết thành chữ trong câu tiếng Anh này. Tránh ghép với phép đổi
  có dấu thập phân để giữ nguyên giá trị.
- `typos` đảo hoặc bỏ chữ ở hai hoặc ba từ, giữ nguyên số và đơn vị.
- `units` đổi một đại lượng trên bản sao, làm tròn tối đa ba chữ số có nghĩa rồi đổi ngược
  chính số hiển thị. Pin chỉ có Wh được diễn đạt bằng dung lượng tương đương ở điện áp
  danh định 14,8 V, nêu cả hai số. Bài có nhật ký giữ nguyên quan sát, chỉ cho phép đổi
  tốc độ đặt khi đổi ngược thu được đúng tốc độ cũ. Loại mẫu nếu sát giới hạn an toàn
  trong phạm vi 3%, nếu đổi quyết định hoặc nếu đáp án cũ trượt bộ chấm chặt.
- `extra` thêm một dữ kiện giả lập độc lập về đồ để lại dưới đất hoặc nhiệt độ hôm qua.
- `chatty` thêm lời chào hoặc lời nhờ.

## Khóa đề khi đến kỳ thi

Trưởng nhóm chạy `python scripts/everyday_bank.py freeze NAME SEED` với tên mới và hạt giống
số nguyên. Lệnh tạo `evals/uav/everyday/NAME/` sau khi chuẩn bị đủ bảy tệp JSONL của tập
`holdout`. Có 32 bài cho mỗi kỹ năng `plan` và `calc`, 24 bài cho mỗi kỹ năng còn lại,
tổng cộng 184 bài. Lệnh từ chối ghi đè. Tệp JSON `MANIFEST` ghi hạt giống, số dòng,
SHA-256 từng tệp và cấu hình lấy từ `skills.registry` tại thời điểm khóa đề.
Khi chấm, dùng đúng định dạng, vai trò, hồ sơ và cách hiển thị đã ghi trong tệp này.

Kiểm thử riêng bằng `PYTHONPATH=src python -m pytest -q tests/unit/test_everyday.py`.
Bài kiểm thử đóng gói chỉ dùng dòng rỗng giả lập trong thư mục tạm.
