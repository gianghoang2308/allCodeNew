import { useState } from 'react'
import { api } from '../api.js'
import PasswordInput from '../PasswordInput.jsx'
import AuthLayout from '../AuthLayout.jsx'

export default function Login({ onLogin, onForgot, notice }) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const res = await api.post('/api/auth/login', { username, password })
      onLogin(res.access_token, res.admin)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthLayout title="Chào mừng trở lại" subtitle="Đăng nhập để quản lý key bản quyền">
      <form onSubmit={submit}>
        {notice && <div className="success">{notice}</div>}
        <label>Tên đăng nhập
          <input value={username} onChange={(e) => setUsername(e.target.value)} autoFocus required autoComplete="username" />
        </label>
        <label>
          <span className="label-row">Mật khẩu
            <button type="button" className="link-btn" onClick={onForgot}>Quên mật khẩu?</button>
          </span>
          <PasswordInput value={password} onChange={(e) => setPassword(e.target.value)} required />
        </label>
        {error && <div className="error" role="alert">{error}</div>}
        <button className="btn primary full" disabled={busy}>{busy ? 'Đang đăng nhập...' : 'Đăng nhập'}</button>
      </form>
    </AuthLayout>
  )
}
