import { useState } from 'react'
import { api } from '../api.js'
import { Icon } from '../ui.jsx'
import AuthLayout from '../AuthLayout.jsx'

export default function ForgotPassword({ onBack }) {
  const [username, setUsername] = useState('')
  const [email, setEmail] = useState('')
  const [sent, setSent] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const res = await api.post('/api/auth/forgot-password', { username: username.trim(), email: email.trim() })
      setSent(res.message)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthLayout title="Quên mật khẩu">
      {sent ? (
        <>
          <div className="success inline-ico"><Icon name="mail" size={16} /> {sent}</div>
          <p className="muted small">Không nhận được email? Kiểm tra lại tên đăng nhập, email (phải là email khôi phục đã cài trong mục Đổi mật khẩu) hoặc liên hệ Super Admin để được đặt lại mật khẩu.</p>
          <button className="btn primary full" onClick={onBack}>Quay lại đăng nhập</button>
        </>
      ) : (
        <form onSubmit={submit}>
          <p className="muted">Nhập tên đăng nhập và email khôi phục đã đăng ký cho tài khoản Admin. Chúng tôi sẽ gửi liên kết đặt lại mật khẩu (hiệu lực 15 phút).</p>
          <label>Tên đăng nhập
            <input value={username} onChange={(e) => setUsername(e.target.value)} autoFocus required autoComplete="username" />
          </label>
          <label>Email khôi phục
            <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="email" />
          </label>
          {error && <div className="error">{error}</div>}
          <button className="btn primary full" disabled={busy}>{busy ? 'Đang gửi...' : 'Gửi liên kết đặt lại mật khẩu'}</button>
          <button type="button" className="btn ghost full mt8" onClick={onBack}>← Quay lại đăng nhập</button>
        </form>
      )}
    </AuthLayout>
  )
}
