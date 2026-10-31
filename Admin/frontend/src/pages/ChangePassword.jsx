import { useState } from 'react'
import { api, fmtDate, setToken } from '../api.js'
import PasswordInput from '../PasswordInput.jsx'
import PasswordRules, { passwordValid } from '../PasswordRules.jsx'

const EMPTY = { current_password: '', new_password: '', confirm_password: '' }

export default function ChangePassword({ me, onUpdated }) {
  const [form, setForm] = useState(EMPTY)
  const [msg, setMsg] = useState(null)
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })

  const mismatch = form.confirm_password && form.new_password !== form.confirm_password
  const same = form.new_password && form.new_password === form.current_password

  const submit = async (e) => {
    e.preventDefault()
    if (mismatch) return setMsg({ error: 'Mật khẩu mới và xác nhận không khớp' })
    if (same) return setMsg({ error: 'Mật khẩu mới phải khác mật khẩu hiện tại' })
    if (!passwordValid(form.new_password, me.username)) return setMsg({ error: 'Mật khẩu mới chưa đáp ứng yêu cầu bảo mật' })
    setBusy(true)
    try {
      const res = await api.post('/api/auth/change-password', form)
      setToken(res.access_token) // phien nay giu dang nhap, cac phien khac bi dang xuat
      onUpdated(res.admin)
      setMsg({ ok: 'Đổi mật khẩu thành công. Các phiên đăng nhập khác của bạn đã bị đăng xuất.' })
      setForm(EMPTY)
    } catch (err) {
      setMsg({ error: err.message })
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <h1>Đổi mật khẩu</h1>
      <div className="two-col">
        <form className="card narrow" onSubmit={submit}>
          <h3>Mật khẩu đăng nhập</h3>
          {me.password_changed_at && <p className="muted small">Đổi lần gần nhất: {fmtDate(me.password_changed_at)}</p>}
          <label>Mật khẩu hiện tại
            <PasswordInput value={form.current_password} required onChange={set('current_password')} />
          </label>
          <label>Mật khẩu mới
            <PasswordInput value={form.new_password} required onChange={set('new_password')} />
          </label>
          <PasswordRules password={form.new_password} username={me.username} />
          {same && <div className="field-error">Mật khẩu mới phải khác mật khẩu hiện tại</div>}
          <label>Xác nhận mật khẩu mới
            <PasswordInput value={form.confirm_password} required onChange={set('confirm_password')} />
          </label>
          {mismatch && <div className="field-error">Mật khẩu xác nhận không khớp</div>}
          {msg?.error && <div className="error">{msg.error}</div>}
          {msg?.ok && <div className="success">{msg.ok}</div>}
          <button className="btn primary" disabled={busy}>{busy ? 'Đang lưu...' : 'Đổi mật khẩu'}</button>
        </form>
        <RecoveryEmail me={me} onUpdated={onUpdated} />
      </div>
    </>
  )
}

function RecoveryEmail({ me, onUpdated }) {
  const [email, setEmail] = useState(me.email || '')
  const [password, setPassword] = useState('')
  const [msg, setMsg] = useState(null)
  const [busy, setBusy] = useState(false)

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    try {
      const admin = await api.post('/api/auth/me/email', { email: email.trim() || null, current_password: password })
      onUpdated(admin)
      setPassword('')
      setMsg({ ok: admin.email ? `Đã lưu email khôi phục: ${admin.email}` : 'Đã bỏ email khôi phục' })
    } catch (err) {
      setMsg({ error: err.message })
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="card narrow" onSubmit={submit}>
      <h3>Email khôi phục</h3>
      <p className="muted small">Dùng cho chức năng “Quên mật khẩu?” ở màn hình đăng nhập.</p>
      {!me.email && <div className="warn-box">Bạn chưa có email khôi phục — nếu quên mật khẩu sẽ phải nhờ Super Admin đặt lại.</div>}
      <label>Email
        <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="ban@congty.com" />
      </label>
      <label>Mật khẩu hiện tại (để xác nhận)
        <PasswordInput value={password} required onChange={(e) => setPassword(e.target.value)} />
      </label>
      {msg?.error && <div className="error">{msg.error}</div>}
      {msg?.ok && <div className="success">{msg.ok}</div>}
      <button className="btn primary" disabled={busy}>Lưu email</button>
    </form>
  )
}
