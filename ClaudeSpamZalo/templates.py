"""Mẫu nội dung tin nhắn (cột phải của GUI). Lưu ở templates.json, dùng chung cho mọi tài khoản."""
import json

import config as cfg

DEFAULT_TEMPLATES = [
    {"name": "Nhắc thanh toán",
     "text": "Kính gửi Quý khách {hoten},\n"
             "Hợp đồng {mahd} của Quý khách có khoản thanh toán {sotien} đồng đến hạn ngày {han}.\n"
             "Quý khách vui lòng thanh toán đúng hạn để tránh phát sinh phí phạt. Xin cảm ơn!"},
    {"name": "Sắp đến hạn",
     "text": "Chào anh/chị {hoten}, hợp đồng {mahd} sẽ đến hạn thanh toán vào ngày {han} "
             "với số tiền {sotien} đồng. Anh/chị vui lòng sắp xếp thanh toán đúng hạn nhé. Trân trọng!"},
    {"name": "Quá hạn",
     "text": "Kính gửi Quý khách {hoten},\n"
             "Hợp đồng {mahd} đã quá hạn thanh toán từ ngày {han}, số tiền cần thanh toán: {sotien} đồng.\n"
             "Đề nghị Quý khách thanh toán sớm hoặc liên hệ lại để được hỗ trợ."},
    {"name": "Quá hạn kéo dài",
     "text": "Kính gửi Quý khách {hoten},\n"
             "Hợp đồng {mahd} đã quá hạn {songay} ngày (hạn {han}), số tiền chưa thanh toán: {sotien} đồng.\n"
             "Đề nghị Quý khách thanh toán ngay hoặc liên hệ lại để thống nhất kế hoạch trả nợ."},
    {"name": "Thông báo cuối",
     "text": "Kính gửi Quý khách {hoten},\n"
             "Đây là thông báo cuối về khoản thanh toán {sotien} đồng của hợp đồng {mahd} (quá hạn từ ngày {han}).\n"
             "Nếu không nhận được phản hồi, chúng tôi buộc phải xử lý theo điều khoản hợp đồng đã ký."},
    {"name": "Cảm ơn đã thanh toán",
     "text": "Cảm ơn Quý khách {hoten} đã thanh toán hợp đồng {mahd}. Chúc Quý khách một ngày tốt lành!"},
    # --- Mẫu theo số ngày quá hạn (soạn từ dữ liệu Book1) ---
    {"name": "Quá hạn 1-10 ngày",
     "text": "Kính gửi Quý khách {hoten},\nHợp đồng {mahd} đã quá hạn {songay} ngày, số tiền cần thanh toán: {sotien} đồng.\nQuý khách vui lòng thanh toán sớm để tránh phát sinh phí phạt. Xin cảm ơn!"},
    {"name": "Quá hạn 11-20 ngày",
     "text": "Kính gửi Quý khách {hoten},\nHợp đồng {mahd} hiện đã quá hạn {songay} ngày với số tiền {sotien} đồng.\nĐề nghị Quý khách thanh toán trong hôm nay để không ảnh hưởng đến lịch sử tín dụng."},
    {"name": "Quá hạn 21-30 ngày",
     "text": "Kính gửi Quý khách {hoten},\nHợp đồng {mahd} đã quá hạn {songay} ngày, số tiền {sotien} đồng.\nQuý khách vui lòng thanh toán ngay để khoản vay không bị chuyển sang nợ quá hạn trên 30 ngày."},
    {"name": "Quá hạn trên 30 ngày",
     "text": "Kính gửi Quý khách {hoten},\nHợp đồng {mahd} đã quá hạn {songay} ngày, tổng số tiền quá hạn: {sotien} đồng.\nKhoản nợ quá hạn có thể ảnh hưởng đến lịch sử tín dụng (CIC) của Quý khách. Đề nghị Quý khách thanh toán ngay hoặc liên hệ lại để được hỗ trợ."},
    {"name": "Hẹn ngày thanh toán",
     "text": "Chào anh/chị {hoten}, hợp đồng {mahd} còn {sotien} đồng đã quá hạn {songay} ngày.\nAnh/chị vui lòng nhắn lại ngày có thể thanh toán để bên em ghi nhận và hỗ trợ ạ."},
    {"name": "Không liên lạc được",
     "text": "Chào anh/chị {hoten}, bên em đã gọi điện về khoản quá hạn {sotien} đồng của hợp đồng {mahd} nhưng chưa liên lạc được. Anh/chị vui lòng gọi lại hoặc nhắn tin cho bên em sớm nhé. Trân trọng!"},
    {"name": "Nhắc giữ cam kết",
     "text": "Chào anh/chị {hoten}, anh/chị đã cam kết thanh toán hợp đồng {mahd}.\nAnh/chị vui lòng thanh toán {sotien} đồng đúng hẹn để tránh phát sinh thêm phí. Cảm ơn anh/chị!"},
    {"name": "Đã thanh toán một phần",
     "text": "Cảm ơn anh/chị {hoten} đã thanh toán một phần hợp đồng {mahd}.\nSố tiền quá hạn còn lại là {sotien} đồng, anh/chị vui lòng hoàn tất sớm nhé. Trân trọng!"},
    # --- Mẫu VPB (Phòng Xử lý nợ) ---
    {"name": "VPB - Thông báo đến hạn",
     "text": "THÔNG BÁO: Ông/Bà {hoten}, hợp đồng {mahd} đã đến hạn thanh toán ngày {han}. Số tiền cần thanh toán: {sotien} VNĐ. Đề nghị nghiêm túc thực hiện nghĩa vụ thanh toán đúng hạn, tránh phát sinh tình trạng quá hạn."},
    {"name": "VPB - Cảnh báo quá hạn",
     "text": "CẢNH BÁO: Ông/Bà {hoten}, hợp đồng {mahd} đã quá hạn {songay} ngày. Số tiền chưa thanh toán: {sotien} VNĐ. Yêu cầu khẩn trương xử lý khoản quá hạn và phản hồi kế hoạch thanh toán ngay trong hôm nay."},
    {"name": "VPB - Quá hạn ảnh hưởng tín dụng",
     "text": "Ông/Bà {hoten}, tình trạng quá hạn {songay} ngày của hợp đồng {mahd} vẫn chưa được xử lý. Việc tiếp tục chậm thanh toán có thể ảnh hưởng đến lịch sử tín dụng. Đề nghị thanh toán {sotien} VNĐ ngay và chủ động liên hệ bộ phận quản lý khoản vay."},
    {"name": "VPB - Chưa ghi nhận thanh toán",
     "text": "Ông/Bà {hoten}, bộ phận quản lý khoản vay chưa ghi nhận thanh toán hợp đồng {mahd}. Đề nghị Quý khách không tiếp tục trì hoãn, chủ động phản hồi tình trạng thanh toán và phương án xử lý khoản tiền {sotien} VNĐ. Hotline: 0964.599.199."},
    {"name": "VPB - Thông báo cuối",
     "text": "THÔNG BÁO CUỐI: Ông/Bà {hoten}, hợp đồng {mahd} đang quá hạn {songay} ngày, số tiền cần thanh toán {sotien} VNĐ. Đề nghị khẩn trương hoàn thành nghĩa vụ thanh toán hoặc liên hệ để được hướng dẫn. Trường hợp tiếp tục không thực hiện, khoản vay sẽ được xem xét xử lý theo hợp đồng và quy định hiện hành."},
    {"name": "VPB - Nhắc trước hạn",
     "text": "NHẮC HẠN: Ông/Bà {hoten}, hợp đồng {mahd} sẽ đến hạn thanh toán ngày {han}, số tiền {sotien} VNĐ. Đề nghị chuẩn bị và thanh toán đúng hạn để tránh phát sinh phí phạt chậm trả."},
    {"name": "VPB - Quá hạn 1-10 ngày",
     "text": "Ông/Bà {hoten}, hợp đồng {mahd} đã quá hạn {songay} ngày, số tiền chưa thanh toán {sotien} VNĐ. Đề nghị thanh toán ngay để tránh phát sinh phí phạt và lãi chậm trả."},
    {"name": "VPB - Vi phạm cam kết",
     "text": "Ông/Bà {hoten}, đến nay chưa ghi nhận khoản thanh toán {sotien} VNĐ của hợp đồng {mahd} theo cam kết. Đề nghị thực hiện ngay trong hôm nay và phản hồi kết quả thanh toán."},
    {"name": "VPB - Không liên lạc được",
     "text": "Ông/Bà {hoten}, bộ phận quản lý khoản vay đã nhiều lần liên hệ về hợp đồng {mahd} (quá hạn {songay} ngày, {sotien} VNĐ) nhưng chưa liên lạc được. Đề nghị Quý khách chủ động liên hệ lại ngay."},
    {"name": "VPB - Thanh toán một phần",
     "text": "Ông/Bà {hoten}, đã ghi nhận một phần thanh toán hợp đồng {mahd}. Số tiền còn lại {sotien} VNĐ cần được thanh toán sớm để chấm dứt tình trạng quá hạn."},
    {"name": "VPB - Xác nhận đã thanh toán",
     "text": "Ông/Bà {hoten}, đã ghi nhận thanh toán hợp đồng {mahd}. Cảm ơn Quý khách đã hợp tác."},
]


def load() -> list[dict]:
    try:
        data = json.loads(cfg.TEMPLATES_FILE.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return data
    except (FileNotFoundError, ValueError):
        pass
    return [dict(t) for t in DEFAULT_TEMPLATES]


def save(templates: list[dict]) -> None:
    cfg.TEMPLATES_FILE.write_text(json.dumps(templates, ensure_ascii=False, indent=2), encoding="utf-8")
