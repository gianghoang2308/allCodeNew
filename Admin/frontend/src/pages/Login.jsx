import { useState } from 'react'
import { api } from '../api.js'
import PasswordInput from '../PasswordInput.jsx'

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
    <div className="center">
      <form className="card login" onSubmit={submit}>
        <h2>🔑 License Admin</h2>
        <p className="muted">Đăng nhập để quản lý key bản quyền</p>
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
        {error && <div className="error">{error}</div>}
        <button className="btn primary full" disabled={busy}>{busy ? 'Đang đăng nhập...' : 'Đăng nhập'}</button>
      </form>
    </div>
  )
}
