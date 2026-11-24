// Kiem tra SDT / email cua khach hang (giong backend app/schemas.py: _customer_phone, _customer_email)
export const PHONE_ERROR = 'Số điện thoại không hợp lệ: cần 10 số, bắt đầu bằng 03, 05, 07, 08 hoặc 09 (vd 0912 345 678)'
export const EMAIL_ERROR = 'Email không hợp lệ (vd ten@gmail.com)'

// Bo dau cach . - ( ), doi +84/84 -> 0. Tra ve '' neu bo trong.
export function normalizePhone(value) {
  let s = (value || '').replace(/[\s.\-()]/g, '')
  if (s.startsWith('+84')) s = '0' + s.slice(3)
  else if (s.startsWith('84') && s.length === 11) s = '0' + s.slice(2)
  return s
}

export function phoneError(value) {
  const s = normalizePhone(value)
  return !s || /^0[35789]\d{8}$/.test(s) ? '' : PHONE_ERROR
}

export function emailError(value) {
  const s = (value || '').trim().toLowerCase()
  return !s || (s.length <= 255 && /^[a-z0-9._%+-]+@[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}$/.test(s)) ? '' : EMAIL_ERROR
}

// Loi cua o SDT + email (rong = hop le); dung de hien duoi o nhap va chan nut Luu
export function contactErrors(form) {
  return { phone: phoneError(form.phone), email: emailError(form.email) }
}
