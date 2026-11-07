const BASE = import.meta.env.VITE_API_URL || ''
const TOKEN_KEY = 'license_admin_token'

export const getToken = () => localStorage.getItem(TOKEN_KEY)
export const setToken = (t) => (t ? localStorage.setItem(TOKEN_KEY, t) : localStorage.removeItem(TOKEN_KEY))

let onUnauthorized = () => {}
export const setUnauthorizedHandler = (fn) => (onUnauthorized = fn)

async function request(method, path, body) {
  const headers = { 'Content-Type': 'application/json' }
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`
  const res = await fetch(BASE + path, { method, headers, body: body ? JSON.stringify(body) : undefined })
  if (res.status === 401 && path !== '/api/auth/login') onUnauthorized()
  if (!res.ok) {
    let msg = `Lỗi ${res.status}`
    try {
      const data = await res.json()
      if (typeof data.detail === 'string') msg = data.detail
      else if (Array.isArray(data.detail)) msg = data.detail.map((d) => `${d.loc?.slice(-1)[0]}: ${d.msg}`).join(', ')
    } catch { /* ignore */ }
    throw new Error(msg)
  }
  return res.json()
}

export const api = {
  get: (p) => request('GET', p),
  post: (p, b) => request('POST', p, b || {}),
  patch: (p, b) => request('PATCH', p, b),
  del: (p) => request('DELETE', p),
  async download(path, filename) {
    const res = await fetch(BASE + path, { headers: { Authorization: `Bearer ${getToken()}` } })
    if (!res.ok) throw new Error(`Lỗi ${res.status}`)
    const url = URL.createObjectURL(await res.blob())
    const a = document.createElement('a')
    a.href = url
    a.download = filename
    a.click()
    URL.revokeObjectURL(url)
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
