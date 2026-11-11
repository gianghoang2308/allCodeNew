"""Source-owned Gmail notice templates, independent from the SMS/Zalo library."""

EMAIL_GROUPS = {
    "notice": "Thông báo",
    "request": "Đề nghị",
    "warning": "Cảnh báo",
}


def _template(group: str, index: int, name: str, subject: str, text: str) -> dict[str, str]:
    return {
        "builtin_id": f"email-{group}-{index}",
        "group": group,
        "name": name,
        "subject": subject,
        "text": text,
    }


DEFAULT_EMAIL_TEMPLATES = (
    _template("notice", 1, "Thông báo khoản vay", "Thong bao thanh toan hop dong {hd}",
              "Kinh gui Quy khach {ten},\n\n"
              "VPBank thong bao thong tin khoan vay cua Quy khach:\n"
              "- Ho ten: {ten}\n- Ma hop dong: {hd}\n- So ngay qua han: {dpd} ngay\n"
              "- Han thanh toan: {han}\n- So tien thanh toan toi thieu: {min}\n- Tong du no: {dn}\n"
              "De nghi Quy khach kiem tra thong tin va chu dong thuc hien nghia vu thanh toan theo hop dong.\n\n"
              "Moi thong tin can ho tro, Quy khach vui long lien he: {lh}.\n\nTran trong,\nVPBank"),
    _template("notice", 2, "Cập nhật hợp đồng", "Cap nhat hop dong vay {hd}",
              "Kinh gui Quy khach {ten},\n\n"
              "VPBank gui den Quy khach thong tin cap nhat ve hop dong vay {hd}.\n\n"
              "Tinh trang hien tai: Qua han {dpd} ngay.\nHan thanh toan: {han}.\n"
              "So tien thanh toan toi thieu: {min}.\nTong du no: {dn}.\n\n"
              "Quy khach vui long chu dong kiem tra va sap xep thanh toan.\n\nLien he ho tro: {lh}.\n\n"
              "Tran trong,\nVPBank"),
    _template("notice", 3, "Thông tin quá hạn", "Thong tin qua han hop dong {hd}",
              "Kinh gui Quy khach {ten},\n\n"
              "VPBank thong tin khoan vay theo hop dong {hd} hien dang ghi nhan {dpd} ngay qua han.\n\n"
              "Thong tin thanh toan:\n- Han thanh toan: {han}\n- So tien toi thieu: {min}\n- Tong du no: {dn}\n"
              "De nghi Quy khach chu dong theo doi nghia vu thanh toan               va lien he {lh} neu can ho tro.\n\n"
              "Tran trong,\nVPBank"),
    _template("notice", 4, "Chi tiết khoản vay", "Chi tiet khoan vay hop dong {hd}",
              "Kinh gui Quy khach {ten},\n\nVPBank gui thong tin chi tiet hop dong vay:\n\n"
              "Ma hop dong: {hd}\nSo ngay qua han: {dpd}\nHan thanh toan: {han}\n"
              "So tien toi thieu can thanh toan: {min}\nTong du no: {dn}\n\n"
              "Quy khach vui long kiem tra thong tin va thuc hien thanh toan theo nghia vu hop dong.\n\n"
              "Hotline ho tro: {lh}.\n\nTran trong,\nVPBank"),
    _template("notice", 5, "Kiểm tra thanh toán", "Kiem tra thanh toan hop dong {hd}",
              "Kinh gui Quy khach {ten},\n\n"
              "VPBank de nghi Quy khach kiem tra tinh trang thanh toan cua hop dong {hd}.\n\n"
              "Khoan vay hien qua han {dpd} ngay.\nHan thanh toan: {han}.\nThanh toan toi thieu: {min}.\n"
              "Tong du no: {dn}.\n\n"
              "Neu da thanh toan, Quy khach vui long doi soat giao dich. Neu can ho tro,               vui long lien he {lh}.\n\n"
              "Tran trong,\nVPBank"),
    _template("request", 1, "Đề nghị thanh toán", "De nghi thanh toan hop dong {hd}",
              "Kinh gui Quy khach {ten},\n\n"
              "VPBank de nghi Quy khach chu dong thuc hien nghia vu thanh toan doi voi hop dong {hd}.\n\n"
              "Tinh trang qua han: {dpd} ngay.\nHan thanh toan: {han}.\nSo tien toi thieu: {min}.\n"
              "Tong du no: {dn}.\n\nQuy khach vui long uu tien sap xep thanh toan trong thoi gian som nhat.\n\n"
              "Lien he ho tro: {lh}.\n\nTran trong,\nVPBank"),
    _template("request", 2, "Khắc phục quá hạn", "Khac phuc qua han hop dong {hd}",
              "Kinh gui Quy khach {ten},\n\nVPBank ghi nhan hop dong {hd} dang qua han {dpd} ngay.\n\n"
              "De nghi Quy khach kiem tra va khac phuc tinh trang qua han.\n\n"
              "So tien thanh toan toi thieu: {min}.\nTong du no: {dn}.\nHan thanh toan: {han}.\n\n"
              "Neu gap kho khan trong qua trinh thanh toan, Quy khach vui long               lien he {lh} de duoc huong dan.\n\n"
              "Tran trong,\nVPBank"),
    _template("request", 3, "Nhắc nghĩa vụ thanh toán", "Nhac nghia vu thanh toan hop dong {hd}",
              "Kinh gui Quy khach {ten},\n\nVPBank gui email nhac lai nghia vu thanh toan theo hop dong {hd}.\n\n"
              "So ngay qua han: {dpd}.\nHan thanh toan: {han}.\nSo tien toi thieu can thanh toan: {min}.\n"
              "Tong du no: {dn}.\n\nDe nghi Quy khach chu dong kiem tra va hoan thanh nghia vu thanh toan.\n\n"
              "Thong tin ho tro: {lh}.\n\nTran trong,\nVPBank"),
    _template("request", 4, "Phản hồi kế hoạch thanh toán", "Phan hoi ke hoach thanh toan hop dong {hd}",
              "Kinh gui Quy khach {ten},\n\n"
              "VPBank de nghi Quy khach phan hoi ve ke hoach thanh toan doi voi hop dong {hd} dang qua han {dpd} ngay.\n\n"
              "Han thanh toan: {han}.\nSo tien toi thieu: {min}.\nTong du no: {dn}.\n\n"
              "Truong hop chua the thanh toan, Quy khach vui long lien he {lh} de trao doi va tim hieu phuong an ho tro phu hop.\n\n"
              "Tran trong,\nVPBank"),
    _template("request", 5, "Ưu tiên xử lý nghĩa vụ", "Uu tien xu ly nghia vu hop dong {hd}",
              "Kinh gui Quy khach {ten},\n\n"
              "VPBank de nghi Quy khach uu tien xu ly nghia vu thanh toan cua hop dong {hd}.\n\n"
              "Khoan vay da qua han {dpd} ngay.\nHan thanh toan: {han}.\nThanh toan toi thieu: {min}.\n"
              "Tong du no: {dn}.\n\nQuy khach vui long chu dong thanh toan va lien he {lh} neu can ho tro.\n\n"
              "Tran trong,\nVPBank"),
    _template("warning", 1, "Cảnh báo khoản vay", "Canh bao qua han hop dong {hd}",
              "Kinh gui Quy khach {ten},\n\nVPBank thong bao hop dong {hd} hien dang qua han {dpd} ngay.\n\n"
              "Thong tin cong no:\n- Han thanh toan: {han}\n- So tien toi thieu: {min}\n- Tong du no: {dn}\n"
              "Viec cham thanh toan co the lam phat sinh lai, phi theo hop dong va anh huong den lich su tin dung theo quy dinh.\n\n"
              "De nghi Quy khach chu dong xu ly.\n\nLien he: {lh}.\n\nTran trong,\nVPBank"),
    _template("warning", 2, "Lưu ý tình trạng quá hạn", "Luu y qua han hop dong {hd}",
              "Kinh gui Quy khach {ten},\n\nVPBank luu y Quy khach ve tinh trang qua han cua hop dong {hd}.\n\n"
              "So ngay qua han: {dpd}.\nHan thanh toan: {han}.\nSo tien toi thieu: {min}.\nTong du no: {dn}.\n\n"
              "Tinh trang cham tra co the anh huong den lich su tin dung theo quy dinh hien hanh.\n\n"
              "De nghi Quy khach kiem tra va chu dong thanh toan.\n\nHo tro: {lh}.\n\nTran trong,\nVPBank"),
    _template("warning", 3, "Khẩn trương khắc phục", "Khan truong khac phuc qua han hop dong {hd}",
              "Kinh gui Quy khach {ten},\n\n"
              "VPBank de nghi Quy khach khan truong khac phuc tinh trang qua han cua hop dong {hd}.\n\n"
              "Tinh trang qua han: {dpd} ngay.\nHan thanh toan: {han}.\nThanh toan toi thieu: {min}.\n"
              "Tong du no: {dn}.\n\n"
              "Vui long chu dong thuc hien nghia vu thanh toan hoac lien he {lh} de duoc huong dan.\n\n"
              "Tran trong,\nVPBank"),
    _template("warning", 4, "Phản hồi tình trạng thanh toán", "Phan hoi tinh trang thanh toan hop dong {hd}",
              "Kinh gui Quy khach {ten},\n\n"
              "VPBank ghi nhan hop dong {hd} chua duoc khac phuc tinh trang qua han {dpd} ngay.\n\n"
              "Thong tin thanh toan:\n- Han thanh toan: {han}\n- So tien toi thieu: {min}\n- Tong du no: {dn}\n"
              "De nghi Quy khach chu dong kiem tra va phan hoi tinh trang thanh toan.\n\n"
              "Lien he: {lh}.\n\nTran trong,\nVPBank"),
    _template("warning", 5, "Thông báo nghĩa vụ thanh toán", "Thong bao nghia vu thanh toan hop dong {hd}",
              "Kinh gui Quy khach {ten},\n\n"
              "VPBank de nghi Quy khach nghiem tuc thuc hien nghia vu thanh toan theo hop dong {hd}.\n\n"
              "Khoan vay dang qua han {dpd} ngay.\nHan thanh toan: {han}.\nSo tien toi thieu: {min}.\n"
              "Tong du no: {dn}.\n\n"
              "Truong hop khong khac phuc, ngan hang co the xem xet cac bien phap xu ly theo hop dong va quy dinh phap luat.\n\n"
                            "Lien he ho tro: {lh}.\n\nTran trong,\nVPBank"),
)
