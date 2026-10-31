import { useEffect, useState } from 'react'
import { api } from '../api.js'
import PasswordInput from '../PasswordInput.jsx'
import PasswordRules, { passwordValid } from '../PasswordRules.jsx'

export default function ResetPassword({ token, onDone, onRequestNew }) {
  const [state, setState] = useState('checking') // checking | invalid | form
  const [invalidMsg, setInvalidMsg] = useState('')
  const [form, setForm] = useState({ new_password: '', confirm_password: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api.post('/api/auth/reset-password/verify', { token })
      .then(() => setState('form'))
      .catch((err) => { setInvalidMsg(err.message); setState('invalid') })
  }, [token])

  const mismatch = form.confirm_password && form.new_password !== form.confirm_password

  const submit = async (e) => {
    e.preventDefault()
    if (!passwordValid(form.new_password)) return setError('Mật khẩu mới chưa đáp ứng yêu cầu bảo mật')
    if (mismatch) return setError('Mật khẩu xác nhận không khớp')
    setBusy(true)
    setError('')
    try {
      const res = await api.post('/api/auth/reset-password', { token, ...form })
      onDone(res.message)
    } catch (err) {
      setError(err.message)
      // Token het han / da dung trong luc dang nhap -> chuyen sang man hinh bao loi
      if (/hết hạn|đã được sử dụng|không hợp lệ/.test(err.message)) { setInvalidMsg(err.message); setState('invalid') }
      setBusy(false)
    }
  }

  return (
    <div className="center">
      <div className="card login">
        <h2>Đặt lại mật khẩu</h2>
        {state === 'checking' && <p className="muted">Đang kiểm tra liên kết...</p>}
        {state === 'invalid' && (
          <>
            <div className="error">{invalidMsg}</div>
            <button className="btn primary full" onClick={onRequestNew}>Yêu cầu liên kết mới</button>
            <button className="btn ghost full mt8" onClick={() => onDone('')}>← Quay lại đăng nhập</button>
          </>
        )}
        {state === 'form' && (
          <form onSubmit={submit}>
            <label>Mật khẩu mới
              <PasswordInput value={form.new_password} required autoFocus
                onChange={(e) => setForm({ ...form, new_password: e.target.value })} />
            </label>
            <PasswordRules password={form.new_password} />
            <label>Xác nhận mật khẩu mới
              <PasswordInput value={form.confirm_password} required
                onChange={(e) => setForm({ ...form, confirm_password: e.target.value })} />
            </label>
            {mismatch && <div className="field-error">Mật khẩu xác nhận không khớp</div>}
            {error && <div className="error">{error}</div>}
            <button className="btn primary full" disabled={busy}>{busy ? 'Đang lưu...' : 'Đặt mật khẩu mới'}</button>
          </form>
        )}
      </div>
    </div>
  )
}
