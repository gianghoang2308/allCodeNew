const BASE = import.meta.env.VITE_API_URL || ''
const TOKEN_KEY = 'license_admin_token'

export const getToken = () => localStorage.getItem(TOKEN_KEY)
export const setToken = (t) => (t ? localStorage.setItem(TOKEN_KEY, t) : localStorage.removeItem(TOKEN_KEY))

let onUnauthorized = () => {}
export const setUnauthorizedHandler = (fn) => (onUnauthorized = fn)

const isJson = (res) => (res.headers.get('content-type') || '').includes('application/json')

// Thong bao de hieu khi server khong tra JSON (vd trang HTML loi cua proxy / sai dia chi API)
function statusMessage(status) {
  if (status === 404) return `Không tìm thấy API (lỗi 404). Kiểm tra địa chỉ máy chủ API (VITE_API_URL).`
  if (status === 405) return `Máy chủ không nhận yêu cầu này (lỗi 405) — có thể đang gọi nhầm trang web tĩnh thay vì API. Kiểm tra địa chỉ máy chủ API (VITE_API_URL).`
  if (status === 429) return 'Bạn thao tác quá nhiều lần, vui lòng thử lại sau.'
  if (status >= 500) return `Máy chủ đang gặp lỗi (lỗi ${status}). Vui lòng thử lại sau.`
  return `Lỗi ${status}`
}

async function errorMessage(res) {
  if (isJson(res)) {
    try {
      const data = await res.json()
      if (typeof data.detail === 'string') return data.detail
      // Loi tu validator cua backend ("Value error, <thong bao tieng Viet>") -> chi hien thong bao
      if (Array.isArray(data.detail)) return data.detail.map((d) => d.msg?.startsWith('Value error, ') ? d.msg.slice(13) : `${d.loc?.slice(-1)[0]}: ${d.msg}`).join(', ')
    } catch { /* body khong phai JSON hop le */ }
  }
  return statusMessage(res.status)
}

async function request(method, path, body) {
  const headers = { 'Content-Type': 'application/json' }
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`
  let res
  try {
    res = await fetch(BASE + path, { method, headers, body: body ? JSON.stringify(body) : undefined })
  } catch {
    throw new Error('Không kết nối được máy chủ. Kiểm tra mạng hoặc địa chỉ máy chủ API.')
  }
  if (res.status === 401 && path !== '/api/auth/login') onUnauthorized()
  if (!res.ok) throw new Error(await errorMessage(res))
  if (res.status === 204) return null
  if (!isJson(res)) {
    throw new Error('Máy chủ trả về dữ liệu không phải JSON (có thể là trang HTML) — kiểm tra địa chỉ máy chủ API (VITE_API_URL).')
  }
  return res.json()
}

export const api = {
  get: (p) => request('GET', p),
  post: (p, b) => request('POST', p, b || {}),
  patch: (p, b) => request('PATCH', p, b),
  del: (p) => request('DELETE', p),
  async download(path, filename) {
    let res
    try {
      res = await fetch(BASE + path, { headers: { Authorization: `Bearer ${getToken()}` } })
    } catch {
      throw new Error('Không kết nối được máy chủ. Kiểm tra mạng hoặc địa chỉ máy chủ API.')
    }
    if (res.status === 401) onUnauthorized()
    if (!res.ok) throw new Error(await errorMessage(res))
    const url = URL.createObjectURL(await res.blob())
    const a = document.createElement('a')
    a.href = url
    a.download = filename
    a.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)   // thu hoi ngay co the lam hong tai file tren mot so trinh duyet
  },
}

// zalo: nhieu goi, toi da 3 may (dang xuat nha slot) | sms (may tinh), sms_mobile (dien thoai), email: 1 may co dinh
// key may tinh va key dien thoai (sms/sms_mobile, email/email_mobile) khong dung lan cho nhau
export const PRODUCTS = [
  ['zalo', 'Zalo'],
  ['sms', 'SMS máy tính'],
  ['sms_mobile', 'SMS điện thoại'],
  ['email', 'Email máy tính'],
  ['email_mobile', 'Email điện thoại'],
]
export const PRODUCT_LABEL = Object.fromEntries(PRODUCTS)
export const isSingleMachine = (product) => ['sms', 'sms_mobile', 'email', 'email_mobile'].includes(product)

export const PLAN_LABEL = { basic: 'Basic', bronze: 'Đồng', silver: 'Bạc', gold: 'Vàng', standard: '1 máy' }

export const PLANS = [
  ['basic', 'Basic — 5 tài khoản'],
  ['bronze', 'Đồng — 10 tài khoản'],
  ['silver', 'Bạc — 15 tài khoản'],
  ['gold', 'Vàng — 20 tài khoản'],
]

// Thoi han hop le (DB chi nhan 30/90/180/365 hoac vinh vien)
export const DURATIONS = [
  ['30', '30 ngày'],
  ['90', '90 ngày'],
  ['180', '180 ngày'],
  ['365', '365 ngày'],
  ['', 'Vĩnh viễn'],
]

export const EVENT_LABEL = {
  create: 'Tạo key', activate: 'Kích hoạt', verify: 'Kiểm tra', login: 'Đăng nhập', deactivate: 'Gỡ máy',
  lock: 'Khóa', unlock: 'Mở khóa', revoke: 'Thu hồi', renew: 'Gia hạn', update: 'Cập nhật',
}

export const fmtDate = (s) => {
  if (!s) return ''
  const d = new Date(s)
  const p = (n) => String(n).padStart(2, '0')
  return `${p(d.getDate())}/${p(d.getMonth() + 1)}/${d.getFullYear()} ${p(d.getHours())}:${p(d.getMinutes())}`
}

export const daysLeft = (s) => Math.ceil((new Date(s) - new Date()) / 86400000)

// ISO (UTC) <-> gia tri cho <input type="datetime-local"> theo gio may
export const toLocalInput = (s) => {
  if (!s) return ''
  const d = new Date(s)
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16)
}
export const fromLocalInput = (v) => (v ? new Date(v).toISOString() : null)

export const copy = (text) => navigator.clipboard?.writeText(text)
