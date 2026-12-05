import { useEffect, useState } from 'react'
import { api, fmtDate } from '../api.js'
import Modal from '../Modal.jsx'
import { ask, Menu, notify } from '../ui.jsx'
import { cacheGet, cacheSet, useRefreshOnShow } from '../hooks.js'
import PasswordInput from '../PasswordInput.jsx'
import PasswordRules, { passwordValid } from '../PasswordRules.jsx'

const EMPTY = { username: '', password: '', email: '', full_name: '', is_superadmin: false }

export default function Admins({ me, active = true }) {
  const [rows, setRows] = useState(() => cacheGet('admins') ?? [])
  const [form, setForm] = useState(EMPTY)
  const [error, setError] = useState('')
  const [editing, setEditing] = useState(null)
  const [resetting, setResetting] = useState(null)

  const load = () => api.get('/api/admins').then((data) => { cacheSet('admins', data); setRows(data) })
    .catch((e) => setError(e.message))
  useEffect(() => { load() }, [])
  useRefreshOnShow(active, load)

  const create = async (e) => {
    e.preventDefault()
    setError('')
    if (!passwordValid(form.password, form.username)) return setError('Mật khẩu chưa đáp ứng yêu cầu bảo mật')
    try {
      await api.post('/api/admins', { ...form, email: form.email.trim(), full_name: form.full_name || null })
      setForm(EMPTY)
      load()
    } catch (err) {
      setError(err.message)
    }
  }

  // confirmMsg: hoi truoc (hop xac nhan); okMsg: thong bao goc man hinh khi xong
  const act = async (fn, confirmMsg, okMsg = 'Đã cập nhật') => {
    const verb = confirmMsg?.match(/^(Xóa|Thu hồi|Gỡ|Khóa|Mở khóa)/)?.[1]   // nut xac nhan ghi dung viec se lam
    if (confirmMsg && !(await ask(confirmMsg, { danger: !!verb && verb !== 'Mở khóa', okText: verb || 'Đồng ý' }))) return
    try {
      await fn()
      notify.ok(okMsg)
      load()
    } catch (err) {
      notify.error(err.message)
    }
  }

  return (
    <>
      <h1>Quản lý Admin</h1>

      <form className="card" onSubmit={create}>
        <h3>Thêm admin mới</h3>
        <div className="grid4">
          <label>Tên đăng nhập
            <input value={form.username} required onChange={(e) => setForm({ ...form, username: e.target.value })} />
          </label>
          <label>Mật khẩu
            <PasswordInput value={form.password} required onChange={(e) => setForm({ ...form, password: e.target.value })} />
          </label>
          <label>Email khôi phục (bắt buộc)
            <input type="email" value={form.email} required placeholder="dùng khi quên mật khẩu" onChange={(e) => setForm({ ...form, email: e.target.value })} />
          </label>
          <label>Họ tên
            <input value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
          </label>
        </div>
        <div className="grid4">
          <div><PasswordRules password={form.password} username={form.username} /></div>
          <label>Quyền
            <select value={form.is_superadmin ? '1' : '0'} onChange={(e) => setForm({ ...form, is_superadmin: e.target.value === '1' })}>
              <option value="0">Admin (key + khách hàng)</option>
              <option value="1">Super Admin (key + khách + admin)</option>
            </select>
          </label>
        </div>
        {error && <div className="error">{error}</div>}
        <button className="btn primary">+ Thêm admin</button>
      </form>

      <div className="card table-wrap">
        <table>
          <thead>
            <tr><th>ID</th><th>Tên đăng nhập</th><th>Họ tên</th><th>Email khôi phục</th><th>Quyền</th><th>Trạng thái</th>
              <th>Đăng nhập gần nhất</th><th>Đổi MK gần nhất</th><th></th></tr>
          </thead>
          <tbody>
            {rows.map((a) => (
              <tr key={a.id}>
                <td>{a.id}</td>
                <td><b>{a.username}</b>{a.id === me.id && <span className="muted small"> (bạn)</span>}</td>
                <td>{a.full_name || '—'}</td>
                <td className="small">{a.email || <span className="text-amber">Chưa có</span>}</td>
                <td><span className={`badge ${a.is_superadmin ? 'plan-vip' : 'plan-basic'}`}>{a.is_superadmin ? 'Super Admin' : 'Admin'}</span></td>
                <td><span className={`badge ${a.is_active ? 'st-active' : 'st-revoked'}`}>{a.is_active ? 'Hoạt động' : 'Đã khóa'}</span></td>
                <td className="small">{fmtDate(a.last_login_at) || '—'}</td>
                <td className="small">{fmtDate(a.password_changed_at) || '—'}</td>
                <td className="actions">
                  <div className="actions-row">
                    <button className="btn sm" onClick={() => setEditing(a)}>Sửa</button>
                    {a.id !== me.id && (
                      <Menu items={[
                        { label: 'Đặt lại mật khẩu', onClick: () => setResetting(a) },
                        { label: a.is_superadmin ? 'Hạ quyền về Admin' : 'Nâng lên Super Admin',
                          onClick: () => act(() => api.patch(`/api/admins/${a.id}`, { is_superadmin: !a.is_superadmin }), null, 'Đã đổi quyền') },
                        { label: a.is_active ? 'Khóa admin' : 'Mở khóa admin', tone: a.is_active ? 'warn' : 'ok',
                          onClick: () => act(() => api.patch(`/api/admins/${a.id}`, { is_active: !a.is_active }), null, a.is_active ? 'Đã khóa admin' : 'Đã mở khóa admin') },
                        { label: 'Xóa admin', tone: 'danger',
                          onClick: () => act(() => api.del(`/api/admins/${a.id}`), `Xóa admin ${a.username}?`, 'Đã xóa admin') },
                      ]} />
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {editing && <EditModal admin={editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); notify.ok('Đã lưu admin'); load() }} />}
      {resetting && <ResetModal admin={resetting} onClose={() => setResetting(null)} onSaved={() => { setResetting(null); notify.ok('Đã đặt lại mật khẩu'); load() }} />}
    </>
  )
}

function EditModal({ admin, onClose, onSaved }) {
  const [form, setForm] = useState({ full_name: admin.full_name || '', email: admin.email || '' })
  const [error, setError] = useState('')
  const submit = async (e) => {
    e.preventDefault()
    try {
      await api.patch(`/api/admins/${admin.id}`, { full_name: form.full_name || null, email: form.email.trim() })
      onSaved()
    } catch (err) {
      setError(err.message)
    }
  }
  return (
    <Modal title={`Sửa admin ${admin.username}`} onClose={onClose}>
      <form onSubmit={submit}>
        <label>Họ tên<input value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} /></label>
        <label>Email khôi phục (bắt buộc, dùng cho “Quên mật khẩu?”)
          <input type="email" value={form.email} required onChange={(e) => setForm({ ...form, email: e.target.value })} />
        </label>
        {error && <div className="error">{error}</div>}
        <div className="row end">
          <button type="button" className="btn ghost" onClick={onClose}>Hủy</button>
          <button className="btn primary">Lưu</button>
        </div>
      </form>
    </Modal>
  )
}

function ResetModal({ admin, onClose, onSaved }) {
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const submit = async (e) => {
    e.preventDefault()
    if (!passwordValid(password, admin.username)) return setError('Mật khẩu chưa đáp ứng yêu cầu bảo mật')
    try {
      await api.patch(`/api/admins/${admin.id}`, { password })
      onSaved()
    } catch (err) {
      setError(err.message)
    }
  }
  return (
    <Modal title={`Đặt lại mật khẩu cho ${admin.username}`} onClose={onClose}>
      <form onSubmit={submit}>
        <div className="hint">Admin này sẽ bị đăng xuất khỏi mọi thiết bị. Hãy gửi mật khẩu tạm cho họ qua kênh an toàn và nhắc đổi ngay sau khi đăng nhập.</div>
        <label>Mật khẩu mới
          <PasswordInput value={password} required autoFocus onChange={(e) => setPassword(e.target.value)} />
        </label>
        <PasswordRules password={password} username={admin.username} />
        {error && <div className="error">{error}</div>}
        <div className="row end">
          <button type="button" className="btn ghost" onClick={onClose}>Hủy</button>
          <button className="btn primary">Đặt lại mật khẩu</button>
        </div>
      </form>
    </Modal>
  )
}
