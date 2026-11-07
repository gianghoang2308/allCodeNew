# SMS Tool • Android

App gửi SMS hàng loạt chạy trực tiếp trên điện thoại Android. App gửi bằng SIM của máy nên không cần máy tính, không cần app SMS Gateway, không cần Wi-Fi. Chỉ cần mạng khi kiểm tra License Key: hỏi server 24 giờ/lần, mất mạng vẫn dùng tiếp được 72 giờ.

## Cài lên điện thoại
1. Chép `release/SMSTool.apk` vào điện thoại rồi mở file để cài. Lần đầu Android hỏi thì cho phép **Cài ứng dụng không rõ nguồn gốc**.
2. Mở app, nhập **key SMS điện thoại** (trên Admin chọn loại *SMS điện thoại* khi tạo key). Key SMS máy tính **không dùng được** trên điện thoại, và ngược lại. Mỗi key chỉ kích hoạt trên 1 điện thoại; muốn đổi điện thoại thì Super Admin gỡ gắn máy trên trang Admin.
3. Cấp quyền **Gửi SMS**, **Điện thoại** (để đọc danh sách SIM khi máy có 2 SIM) và **Thông báo**.
4. Vào **⋮ › Cài đặt cho máy**. Lần đầu mở app, nếu máy chưa tắt tối ưu pin thì app tự gợi ý mục này. Làm đủ 3 bước để app gửi tiếp khi tắt màn hình:
   - **Tắt tối ưu pin**: bấm nút là Android hỏi, chọn *Cho phép*.
   - **Cho phép chạy nền / tự khởi động**: app tự nhận hãng máy và mở đúng màn hình cài đặt của hãng đó (Xiaomi/Redmi/POCO, Oppo/Realme/OnePlus, Vivo/iQOO, Huawei/Honor, Samsung, Asus, Nokia). Máy hãng khác thì app mở trang Thông tin ứng dụng.
   - **Quyền của app**. Riêng Xiaomi phải bật thêm "Gửi SMS = Luôn cho phép" trong mục Quyền khác.
   - Bên dưới 3 bước có hướng dẫn bằng chữ cho từng hãng.

## Mẫu Excel (dùng chung cho mọi tool)
| Họ và tên | Mã hợp đồng | Số ngày quá hạn | Số tiền thanh toán | Số điện thoại | Email | Hạn thanh toán | Nội dung |

- Bắt buộc phải có 3 cột: Họ và tên, Mã hợp đồng, Số điện thoại. Cột "Số ngày quá hạ" (thiếu chữ n) vẫn đọc được.
- Đọc thẳng được file xuất từ hệ thống ngân hàng: Tên khách → Họ và tên, Thông tin khoản vay → Mã hợp đồng, DPD LD → Số ngày quá hạn, OD → Số tiền, T24_MOBILE → Số điện thoại, T24_EMAIL → Email; cột khác (OD30...) dùng được trong mẫu dạng `{OD30}`.
- Cách app xử lý ô **Nội dung**:
  - **Để trống**: app tự gán mẫu theo *Số ngày quá hạn*. Nếu ô đó trống thì app tự tính từ *Hạn thanh toán*.
    - Chưa đến hạn (< 0 ngày) → VPB - Nhắc trước hạn
    - Đúng ngày hạn (0) → VPB - Thông báo đến hạn
    - Quá 1–10 ngày → VPB - Quá hạn 1-10 ngày
    - Quá 11–30 ngày → VPB - Cảnh báo quá hạn
    - Quá 31–90 ngày → VPB - Quá hạn ảnh hưởng tín dụng
    - Quá trên 90 ngày → VPB - Thông báo cuối
    - Mẫu VPB bị xóa / đổi tên thì dùng mẫu cũ cùng mức (Nhắc trước hạn, Đến hạn, Quá hạn, Quá hạn kéo dài, Thông báo cuối).
  - **Ghi đúng tên một mẫu**: dùng mẫu đó.
  - **Ghi đoạn văn riêng**: gửi đoạn đó.
- Trong mẫu và trong đoạn văn đều dùng được các biến `{hoten}` `{mahd}` `{songay}` `{sotien}` `{han}` `{sdt}` hoặc `{tên cột Excel bất kỳ}`.
- **Xuất Excel kết quả** ghi lại đúng 8 cột trên (Nội dung đã thay biến) + cột Trạng thái ở cuối.

## Trạng thái tin
- Cột Trạng thái (trên app và trong file Excel xuất ra): **Đã gửi**, **Chưa gửi** hoặc **Chưa xác nhận**. Trong lúc gửi thì hiện **Đang gửi**.
- Tin đã gửi được tự **bỏ tích**: bấm Gửi lần nữa chỉ gửi các dòng còn tích (gửi lỗi / chưa tới lượt).
- Tin chưa gửi được thì dưới tên khách có dòng **Lý do** màu đỏ:
  - lỗi gửi (hết tiền, không có sóng...)
  - nhà mạng báo tin không tới máy khách
- **Chưa xác nhận**: điện thoại chưa báo kết quả (có thể khách đã nhận). App bỏ tích, hãy xem trong app Tin nhắn trước khi tích gửi lại.
- Import lại file kết quả: khách có Trạng thái *Đã gửi* hoặc *Chưa xác nhận* tự bỏ tích, nên không bị gửi lần 2.

Gửi nhiều tin liên tục thì Android có thể hỏi "cho phép gửi nhiều tin nhắn": chọn **Luôn cho phép**. Nên để giãn cách ≥ 30 giây/tin, nhà mạng dễ khóa SIM nếu gửi dồn dập.

## Build APK (Windows)
Công cụ đã cài ở `D:\Programs`: `jdk-17.0.21+9`, `android-sdk`, `gradle-8.10.2`.
```powershell
$env:JAVA_HOME = "D:\Programs\jdk-17.0.21+9"
cd D:\allCode\sms_android
.\gradlew.bat assembleRelease      # -> app\build\outputs\apk\release\app-release.apk
.\gradlew.bat testDebugUnitTest    # test đọc Excel / tự gán mẫu
```
`local.properties` (đường dẫn SDK), `keystore/release.jks` và `keystore.properties` (mật khẩu) **không commit lên git**.
**Hãy sao lưu thư mục `keystore/` và file `keystore.properties`.** Mất khóa này thì bản APK mới không cài đè được lên bản cũ: phải gỡ app ra, mất key đã kích hoạt và mẫu tin đã lưu.

Mỗi lần phát hành bản mới, tăng `versionCode` trong `app/build.gradle.kts`.
