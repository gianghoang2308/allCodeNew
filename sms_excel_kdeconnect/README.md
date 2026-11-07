# SMS Excel • SMS Gateway (Windows 11)

Gửi SMS bằng SIM điện thoại Android qua app **SMS Gateway for Android** (https://sms-gate.app): điện thoại và máy tính **không cần chung Wi-Fi**, ở đâu cũng được, chỉ cần có Internet. Bản cũ dùng KDE Connect (cùng Wi-Fi) được lưu ở `release/SMSTool_KDEConnect.zip`.

## Tính năng hiện có
- Ứng dụng desktop Python/PySide6.
- Import `.xlsx` với các cột `SĐT`, `Tên người nhận`, `Mã hồ sơ` (bắt buộc), `Hạn thanh toán`, `Số tiền`, `Nội dung tin nhắn` (không bắt buộc) và cột bất kỳ khác.
- Cột mẫu tin nhắn bên phải (giống tool Zalo): thêm/sửa/xóa mẫu, sao chép, **Áp dụng** cho khách đang chọn (Ctrl/Shift chọn nhiều), **🎲 Random mẫu** cho các người nhận đã tích. Mẫu lưu ở `~/SMSExcelKDEConnect/sms_templates.json`.
- Trong mẫu gõ `{tên cột Excel}` để điền thông tin khách: `{hoten}` `{mahd}` `{han}` `{sotien}` `{sdt}` hoặc `{Địa chỉ}`...
- Nhấp đúp 1 dòng để sửa tin riêng cho khách đó. Đếm ký tự/số tin, nút bỏ dấu; tích "Gửi không dấu" để mọi tin chỉ tốn 160 ký tự/tin.
- Bảng dữ liệu, tìm kiếm, chọn/bỏ chọn, kiểm tra trường thiếu và số điện thoại sơ bộ.
- Xem trước tối đa 20 tin mỗi lần.
- Lưu trữ SQLite cho lịch sử (schema đã sẵn sàng).

## Cài đặt
1. Cài Python 3.11+ trên Windows 11.
2. Giải nén thư mục.
3. Mở Terminal/PowerShell trong thư mục dự án:
   ```powershell
   py -m venv .venv
   .\\.venv\\Scripts\\Activate.ps1
   pip install -r requirements.txt
   python main.py
   ```
4. Trên điện thoại Android: cài app **SMS Gateway for Android**, cấp quyền SMS, bật **Cloud server** → **Online**. App hiện Username / Password.
5. Trong tool bấm **📱 Kết nối điện thoại**, nhập Username / Password → **Kiểm tra & Lưu** (chỉ làm 1 lần; mật khẩu mã hóa bằng Windows DPAPI, lưu ở `~/SMSExcelKDEConnect/gateway.json`).
6. Trên điện thoại tắt **tối ưu hóa pin** cho app để app luôn chạy nền.

Đóng gói exe: `powershell -ExecutionPolicy Bypass -File ..\build_tools.ps1 -Only SMS` → `release\SMSTool.zip` (không cần cài gì thêm trên máy tính).

## Định dạng Excel (mẫu chuẩn dùng chung cho mọi tool)
Dòng đầu tiên là tiêu đề:

`Họ và tên | Mã hợp đồng | Số ngày quá hạn | Số tiền thanh toán | Số điện thoại | Email | Hạn thanh toán | Nội dung`

- Bắt buộc: Họ và tên, Mã hợp đồng, Số điện thoại.
- Đọc thẳng được file xuất từ hệ thống: Tên khách, Thông tin khoản vay, DPD LD, OD, T24_MOBILE, T24_EMAIL (cột khác như OD30 dùng trong mẫu dạng `{OD30}`).
- Cách tool xử lý ô **Nội dung**:
  - Để trống → tool tự gán mẫu theo *Số ngày quá hạn* (trống thì tính từ *Hạn thanh toán*): < 0 VPB - Nhắc trước hạn · 0 VPB - Thông báo đến hạn · 1–10 VPB - Quá hạn 1-10 ngày · 11–30 VPB - Cảnh báo quá hạn · 31–90 VPB - Quá hạn ảnh hưởng tín dụng · > 90 VPB - Thông báo cuối (mẫu VPB bị xóa thì dùng mẫu cũ cùng mức).
  - Ghi đúng tên một mẫu → dùng mẫu đó.
  - Ghi đoạn văn khác → gửi đoạn đó.
- Biến dùng trong mẫu: `{hoten}` `{mahd}` `{songay}` `{sotien}` `{han}` `{sdt}` hoặc `{tên cột bất kỳ}`.
- **Xuất Excel** ra đúng 8 cột trên (Nội dung đã thay biến) + cột Trạng thái ở cuối.

**Quan trọng:** đặt cột Số điện thoại và Mã hợp đồng ở định dạng Text trước khi nhập dữ liệu để giữ số 0 đầu.

Bản chạy trực tiếp trên điện thoại (không cần máy tính): xem `../sms_android/README.md`.

## Trạng thái gửi
- Cột Trạng thái (trong bảng và trong file Excel xuất ra) chỉ có **Đã gửi** hoặc **Chưa gửi**. Trong lúc gửi thì hiện **Đang gửi**.
- Rê chuột vào ô Trạng thái để xem chi tiết / lý do tin chưa gửi được (Thất bại, Chưa xác nhận...).
- **Chưa xác nhận** nghĩa là điện thoại chưa báo lại kết quả: kiểm tra trên điện thoại trước khi gửi lại.
- Import lại file kết quả: khách có Trạng thái *Đã gửi* tự bỏ tích, nên không bị gửi lần 2.

Chế độ Cloud: nội dung tin đi qua máy chủ của sms-gate.app. Muốn kín hoàn toàn thì tự dựng máy chủ riêng và nhập địa chỉ vào ô **Máy chủ**.
