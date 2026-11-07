# Email Tool • Android

App gửi email hàng loạt chạy trực tiếp trên điện thoại Android, gửi bằng Gmail của người dùng (SMTP `smtp.gmail.com:465` + Mật khẩu ứng dụng), giống tool Email bản PC (`SendingEmail/`). Không cần máy tính. Cần mạng để gửi email và để kiểm tra License Key (hỏi server 24 giờ/lần, mất mạng vẫn mở app được 72 giờ).

## Cài lên điện thoại
1. Chép `release/EmailTool.apk` vào điện thoại rồi mở file để cài. Lần đầu Android hỏi thì cho phép **Cài ứng dụng không rõ nguồn gốc**.
2. Mở app, nhập **key Email điện thoại** (trên Admin chọn loại *Email điện thoại* khi tạo key). Key Email máy tính **không dùng được** trên điện thoại, và ngược lại. Mỗi key chỉ kích hoạt trên 1 điện thoại; đổi điện thoại thì Super Admin gỡ gắn máy trên trang Admin.
3. Vào **⋮ › 📧 Gmail gửi thư**: nhập địa chỉ Gmail, **Mật khẩu ứng dụng** 16 ký tự (không phải mật khẩu Gmail; bật Xác minh 2 bước rồi tạo ở https://myaccount.google.com/apppasswords) và tên người gửi. Bấm **Kiểm tra & Lưu**: app đăng nhập thử rồi mới lưu. Mật khẩu được mã hóa bằng Android Keystore, chỉ máy đó giải mã được.
4. Vào **⋮ › ⚙ Cài đặt cho máy**: tắt tối ưu pin + cho phép chạy nền để app gửi tiếp khi tắt màn hình.

## Mẫu Excel (dùng chung cho mọi tool)
| Họ và tên | Mã hợp đồng | Số ngày quá hạn | Số tiền thanh toán | Số điện thoại | Email | Hạn thanh toán | Nội dung |

- Bắt buộc có cột **Email** (T24_EMAIL cũng được). Đọc tên cột giống bản PC, kể cả khớp gần đúng (cột có chữ "email", "tên", "hợp đồng"...).
- Ô **Nội dung**:
  - **Để trống**: tự gán mẫu theo *Số ngày quá hạn* (trống thì tính từ *Hạn thanh toán*): < 0 → VPB - Nhắc trước hạn · 0 → VPB - Thông báo đến hạn · 1–10 → VPB - Quá hạn 1-10 ngày · 11–30 → VPB - Cảnh báo quá hạn · 31–90 → VPB - Quá hạn ảnh hưởng tín dụng · > 90 → VPB - Thông báo cuối. Mẫu VPB bị xóa / đổi tên thì dùng mẫu cũ cùng mức.
  - **Ghi đúng tên một mẫu**: dùng mẫu đó.
  - **Ghi đoạn văn riêng**: gửi đoạn đó, tiêu đề "Thông báo thanh toán hợp đồng {mahd}".
- Biến dùng được trong tiêu đề và nội dung: `{hoten}` `{mahd}` `{songay}` `{sotien}` `{han}` `{email}` `{sdt}` hoặc `{tên cột Excel bất kỳ}`.
- Email gửi đi gồm bản chữ thường + bản HTML chữ Times New Roman 12pt (dòng trống = sang đoạn mới), giống bản PC.
- **Xuất Excel kết quả** ghi lại 8 cột chuẩn (Nội dung = email đã điền biến) + cột Trạng thái.

## Trạng thái
- **Đã gửi** / **Chưa gửi**, trong lúc gửi hiện **Đang gửi**.
- Email gửi được tự **bỏ tích**: bấm Gửi lần nữa chỉ gửi các dòng còn tích (gửi lỗi / chưa tới lượt), khách không nhận 2 lần.
- Gửi lỗi thì dưới tên khách có dòng **Lý do** (Gmail từ chối địa chỉ, mất mạng...), dòng vẫn được tích để gửi lại.
- **Chưa xác nhận**: mất kết nối đúng lúc Gmail đang nhận email, có thể khách đã nhận. App bỏ tích, hãy xem mục *Đã gửi* trong Gmail trước khi tích gửi lại.
- Sai Gmail / Mật khẩu ứng dụng, Gmail báo hết hạn mức trong ngày (~500 email/ngày với Gmail cá nhân) hoặc mất mạng 2 lần liền: app dừng cả lượt và báo lý do.
- Import lại file kết quả: khách có Trạng thái *Đã gửi* hoặc *Chưa xác nhận* tự bỏ tích.

## Build APK (Windows)
Công cụ ở `D:\Programs`: `jdk-17.0.21+9`, `android-sdk`, `gradle-8.10.2`.
```powershell
$env:JAVA_HOME = "D:\Programs\jdk-17.0.21+9"
cd D:\allCode\email_android
.\gradlew.bat testDebugUnitTest    # test đọc Excel, mẫu email, SMTP (máy chủ giả)
.\gradlew.bat assembleRelease      # -> app\build\outputs\apk\release\app-release.apk (chép sang release\EmailTool.apk)
```
Thử đăng nhập Gmail thật (không gửi thư): đặt biến môi trường `GMAIL_USER`, `GMAIL_PASS` rồi chạy `testDebugUnitTest` (test `GmailLoginTest`).

Dùng chung khóa ký với app SMS: `keystore/release.jks` + `keystore.properties` (**không commit**, hãy sao lưu). Mất khóa thì bản mới không cài đè được bản cũ.
Mỗi lần phát hành bản mới, tăng `versionCode` trong `app/build.gradle.kts`.
