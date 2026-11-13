import { useState } from 'react'
import { api } from '../api.js'

export default function ForgotPassword({ onBack }) {
  const [username, setUsername] = useState('')
  const [sent, setSent] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const res = await api.post('/api/auth/forgot-password', { username: username.trim() })
      setSent(res.message)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="center">
      <div className="card login">
        <h2>Quên mật khẩu</h2>
        {sent ? (
          <>
            <div className="success">📧 {sent}</div>
            <p className="muted small">Không nhận được email? Kiểm tra lại tên đăng nhập và hộp thư Spam. Tài khoản có tên đăng nhập không phải email thì phải cài Email khôi phục (mục Đổi mật khẩu) trước — nếu chưa cài, hãy liên hệ Super Admin để được đặt lại mật khẩu.</p>
            <button className="btn primary full" onClick={onBack}>Quay lại đăng nhập</button>
          </>
        ) : (
          <form onSubmit={submit}>
            <p className="muted">Nhập tên đăng nhập (hoặc email khôi phục) của tài khoản Admin. Chúng tôi sẽ gửi liên kết đặt lại mật khẩu tới email của tài khoản (hiệu lực 15 phút).</p>
            <label>Tên đăng nhập hoặc email
              <input value={username} onChange={(e) => setUsername(e.target.value)} autoFocus required autoComplete="username" />
            </label>
            {error && <div className="error">{error}</div>}
            <button className="btn primary full" disabled={busy}>{busy ? 'Đang gửi...' : 'Gửi liên kết đặt lại mật khẩu'}</button>
            <button type="button" className="btn ghost full mt8" onClick={onBack}>← Quay lại đăng nhập</button>
          </form>
        )}
      </div>
    </div>
  )
}
