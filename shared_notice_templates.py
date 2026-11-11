"""Canonical SMS/Zalo notice templates shared by the desktop tools."""

NOTICE_GROUPS = {
    "notice": "Thông báo",
    "request": "Đề nghị",
    "warning": "Cảnh báo",
}


def _template(group: str, index: int, name: str, text: str) -> dict[str, str]:
    return {
        "builtin_id": f"{group}-{index}",
        "name": name,
        "group": group,
        "text": text,
    }


DEFAULT_NOTICE_TEMPLATES = (
    _template("notice", 1, "Thông báo khoản vay",
              "Kính gửi Quý khách {ten},\n"
              "VPBank thông báo hợp đồng {hd} hiện có số ngày quá hạn: {dpd} ngày.\n"
              "Hạn thanh toán: {han}. Số tiền thanh toán tối thiểu: {min}. Tổng dư nợ: {dn}.\n"
              "Quý khách vui lòng kiểm tra và chủ động thực hiện nghĩa vụ thanh toán. Hỗ trợ: {lh}."),
    _template("notice", 2, "Cập nhật hợp đồng",
              "Kính gửi Quý khách {ten}, VPBank cập nhật thông tin hợp đồng {hd}:\n"
              "Quá hạn {dpd} ngày, hạn thanh toán {han}, số tiền tối thiểu {min}, tổng dư nợ {dn}.\n"
              "Vui lòng sắp xếp thanh toán hoặc liên hệ {lh} để được hỗ trợ."),
    _template("notice", 3, "Thông tin quá hạn",
              "Kính gửi Quý khách {ten}, hợp đồng {hd} đang ghi nhận quá hạn {dpd} ngày.\n"
              "Hạn thanh toán: {han}; số tiền thanh toán tối thiểu: {min}; tổng dư nợ: {dn}.\n"
              "Đề nghị Quý khách chủ động theo dõi và thực hiện nghĩa vụ thanh toán. Liên hệ: {lh}."),
    _template("notice", 4, "Chi tiết khoản vay",
              "Kính gửi Quý khách {ten}, VPBank gửi thông tin hợp đồng {hd}:\n"
              "Quá hạn {dpd} ngày | Hạn thanh toán {han} | Thanh toán tối thiểu {min} | Tổng dư nợ {dn}.\n"
              "Quý khách vui lòng kiểm tra thông tin. Hỗ trợ: {lh}."),
    _template("notice", 5, "Kiểm tra thanh toán",
              "Kính gửi Quý khách {ten}, VPBank đề nghị kiểm tra tình trạng thanh toán hợp đồng {hd}.\n"
              "Hiện quá hạn {dpd} ngày; hạn thanh toán {han}; số tiền tối thiểu {min}; tổng dư nợ {dn}.\n"
              "Nếu cần hỗ trợ, vui lòng liên hệ {lh}."),
    _template("request", 1, "Đề nghị thanh toán",
              "Kính gửi Quý khách {ten}, VPBank đề nghị Quý khách thực hiện nghĩa vụ thanh toán cho hợp đồng {hd}.\n"
              "Tình trạng quá hạn: {dpd} ngày. Hạn thanh toán: {han}. Số tiền tối thiểu: {min}. Tổng dư nợ: {dn}.\n"
              "Vui lòng ưu tiên sắp xếp thanh toán trong thời gian sớm nhất. Hỗ trợ: {lh}."),
    _template("request", 2, "Khắc phục quá hạn",
              "Kính gửi Quý khách {ten}, VPBank ghi nhận hợp đồng {hd} đang quá hạn {dpd} ngày.\n"
              "Đề nghị Quý khách kiểm tra và khắc phục tình trạng quá hạn. Số tiền tối thiểu {min}; tổng dư nợ {dn}; hạn thanh toán {han}.\n"
              "Liên hệ {lh} nếu cần hướng dẫn."),
    _template("request", 3, "Nhắc nghĩa vụ thanh toán",
              "Kính gửi Quý khách {ten}, VPBank nhắc lại nghĩa vụ thanh toán hợp đồng {hd}.\n"
              "Quá hạn {dpd} ngày; hạn thanh toán {han}; số tiền tối thiểu {min}; tổng dư nợ {dn}.\n"
              "Đề nghị Quý khách chủ động kiểm tra và hoàn thành nghĩa vụ thanh toán. Hỗ trợ: {lh}."),
    _template("request", 4, "Phản hồi kế hoạch thanh toán",
              "Kính gửi Quý khách {ten}, hợp đồng {hd} đang quá hạn {dpd} ngày.\n"
              "Hạn thanh toán {han}; số tiền tối thiểu {min}; tổng dư nợ {dn}.\n"
              "VPBank đề nghị Quý khách phản hồi kế hoạch thanh toán hoặc liên hệ {lh} để được hỗ trợ."),
    _template("request", 5, "Ưu tiên xử lý nghĩa vụ",
              "Kính gửi Quý khách {ten}, VPBank đề nghị ưu tiên xử lý nghĩa vụ thanh toán hợp đồng {hd}.\n"
              "Khoản vay quá hạn {dpd} ngày; hạn thanh toán {han}; số tiền tối thiểu {min}; tổng dư nợ {dn}.\n"
              "Quý khách vui lòng chủ động thanh toán và liên hệ {lh} khi cần hỗ trợ."),
    _template("warning", 1, "Cảnh báo khoản vay",
              "Kính gửi Quý khách {ten}, hợp đồng {hd} hiện quá hạn {dpd} ngày.\n"
              "Hạn thanh toán {han}; số tiền tối thiểu {min}; tổng dư nợ {dn}.\n"
              "Việc chậm thanh toán có thể phát sinh lãi, phí theo hợp đồng và ảnh hưởng lịch sử tín dụng. Đề nghị Quý khách chủ động xử lý. Liên hệ: {lh}."),
    _template("warning", 2, "Lưu ý tình trạng quá hạn",
              "Kính gửi Quý khách {ten}, VPBank lưu ý hợp đồng {hd} đang quá hạn {dpd} ngày.\n"
              "Hạn thanh toán {han}; số tiền tối thiểu {min}; tổng dư nợ {dn}.\n"
              "Tình trạng chậm trả có thể ảnh hưởng lịch sử tín dụng. Đề nghị kiểm tra và chủ động thanh toán. Hỗ trợ: {lh}."),
    _template("warning", 3, "Khẩn trương khắc phục",
              "Kính gửi Quý khách {ten}, VPBank đề nghị khẩn trương khắc phục quá hạn của hợp đồng {hd}.\n"
              "Quá hạn {dpd} ngày; hạn thanh toán {han}; số tiền tối thiểu {min}; tổng dư nợ {dn}.\n"
              "Vui lòng thực hiện nghĩa vụ thanh toán hoặc liên hệ {lh} để được hướng dẫn."),
    _template("warning", 4, "Phản hồi tình trạng thanh toán",
              "Kính gửi Quý khách {ten}, VPBank chưa ghi nhận việc khắc phục quá hạn {dpd} ngày của hợp đồng {hd}.\n"
              "Hạn thanh toán {han}; số tiền tối thiểu {min}; tổng dư nợ {dn}.\n"
              "Đề nghị Quý khách kiểm tra và phản hồi tình trạng thanh toán. Liên hệ: {lh}."),
    _template("warning", 5, "Thông báo nghĩa vụ thanh toán",
              "Kính gửi Quý khách {ten}, VPBank thông báo nghĩa vụ thanh toán của hợp đồng {hd} đang quá hạn {dpd} ngày.\n"
              "Hạn thanh toán {han}; số tiền tối thiểu {min}; tổng dư nợ {dn}.\n"
              "Đề nghị Quý khách sớm hoàn thành nghĩa vụ hoặc liên hệ {lh} để được hỗ trợ."),
)
