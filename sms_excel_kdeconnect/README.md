# SMS Excel • KDE Connect (Windows 11)

## Tính năng hiện có
- Ứng dụng desktop Python/PySide6.
- Import `.xlsx` với 4 cột: `SĐT`, `Tên người nhận`, `Mã hồ sơ`, `Nội dung tin nhắn`.
- Mỗi dòng giữ nội dung tin nhắn nguyên văn, không tự viết lại.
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
4. Cài KDE Connect trên Windows và Android, kết nối cùng mạng và ghép đôi hai thiết bị.
5. Trong Android, kiểm tra quyền SMS của KDE Connect nếu phiên bản ứng dụng yêu cầu.

## Định dạng Excel
Dòng đầu tiên phải là tiêu đề. Tên cột có thể dùng các tên tương đương:
- SĐT (hoặc SĐT / Số điện thoại / Phone)
- Tên người nhận (hoặc Họ tên / Name)
- Mã hồ sơ (hoặc Mã hợp đồng / Case ID)
- Nội dung tin nhắn (hoặc Message / SMS)

**Quan trọng:** đặt cột SĐT và Mã hồ sơ ở định dạng Text trước khi nhập dữ liệu để giữ số 0 đầu và mã có số 0 đầu.

## Giới hạn gửi SMS
Ứng dụng hiện cung cấp nhập Excel, xem trước và kiểm tra kết nối. Chức năng gửi SMS thật chưa được bật: các bản KDE Connect Windows khác nhau có thể không cung cấp cùng lệnh CLI gửi SMS. Cần xác minh phiên bản cài đặt và tích hợp adapter phù hợp trước khi gửi; ứng dụng không được phép báo “đã gửi” nếu chưa có xác nhận thực tế từ Android.
