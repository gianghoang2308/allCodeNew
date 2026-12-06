import { useState } from 'react'
import { api, fmtDate } from '../api.js'
import Modal from '../Modal.jsx'
import { Menu, notify, RefreshError, runAction, TableStatus } from '../ui.jsx'
import { cacheGet, cacheSet, useAutoLoad, useRefreshOnShow } from '../hooks.js'
import PasswordInput from '../PasswordInput.jsx'
import PasswordRules, { passwordValid } from '../PasswordRules.jsx'

const EMPTY = { username: '', password: '', email: '', full_name: '', is_superadmin: false }

export default function Admins({ me, active = true }) {
  // null = dang tai lan dau (chua co du lieu cu trong bo nho tam)
  const [rows, setRows] = useState(() => cacheGet('admins') ?? null)
  const [loadError, setLoadError] = useState('')
  const [form, setForm] = useState(EMPTY)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [editing, setEditing] = useState(null)
  const [resetting, setResetting] = useState(null)

  const load = async () => {
    setLoadError('')
    try {
      const data = await api.get('/api/admins')
      cacheSet('admins', data)
      setRows(data)
    } catch (e) {
      setLoadError(e.message)
    }
  }
  useAutoLoad(load, [])
  useRefreshOnShow(active, load)

  const create = async (e) => {
    e.preventDefault()
    setError('')
    if (!passwordValid(form.password, form.username)) return setError('Mật khẩu chưa đáp ứng yêu cầu bảo mật — xem các điều kiện bên dưới ô mật khẩu.')
    setBusy(true)
    try {
      await api.post('/api/admins', { ...form, email: form.email.trim(), full_name: form.full_name || null })
      notify.ok(`Đã thêm admin ${form.username}`)
      setForm(EMPTY)
      load()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  const run = (fn, opts) => runAction(fn, { ...opts, after: load })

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
        {error && <div className="error" role="alert">{error}</div>}
        <button className="btn primary" disabled={busy}>{busy ? 'Đang thêm...' : '+ Thêm admin'}</button>
      </form>

      {rows && <RefreshError error={loadError} onRetry={load} />}
      <div className="card table-wrap">
        <table className="cards-mobile">
          <thead>
            <tr><th>ID</th><th>Tên đăng nhập</th><th>Họ tên</th><th>Email khôi phục</th><th>Quyền</th><th>Trạng thái</th>
              <th>Đăng nhập gần nhất</th><th>Đổi MK gần nhất</th><th></th></tr>
          </thead>
          <tbody>
            <TableStatus cols={9} rows={rows} error={loadError} onRetry={load} empty="Chưa có admin nào" />
            {rows?.map((a) => (
              <tr key={a.id}>
                <td data-label="ID">{a.id}</td>
                <td className="card-title"><b>{a.username}</b>{a.id === me.id && <span className="muted small"> (bạn)</span>}</td>
                <td data-label="Họ tên">{a.full_name || '—'}</td>
                <td className="small" data-label="Email">{a.email || <span className="text-amber">Chưa có</span>}</td>
                <td data-label="Quyền"><span className={`badge ${a.is_superadmin ? 'plan-vip' : 'plan-basic'}`}>{a.is_superadmin ? 'Super Admin' : 'Admin'}</span></td>
                <td data-label="Trạng thái"><span className={`badge ${a.is_active ? 'st-active' : 'st-revoked'}`}>{a.is_active ? 'Hoạt động' : 'Đã khóa'}</span></td>
                <td className="small" data-label="Đăng nhập">{fmtDate(a.last_login_at) || '—'}</td>
                <td className="small" data-label="Đổi MK">{fmtDate(a.password_changed_at) || '—'}</td>
                <td className="actions">
                  <div className="actions-row">
                    <button className="btn sm" onClick={() => setEditing(a)}>Sửa</button>
                    {a.id !== me.id && (
                      <Menu items={[
                        { label: 'Đặt lại mật khẩu', onClick: () => setResetting(a) },
                        a.is_superadmin
                          ? { label: 'Hạ quyền về Admin',
                              onClick: () => run(() => api.patch(`/api/admins/${a.id}`, { is_superadmin: false }), {
                                confirm: `Hạ quyền ${a.username} về Admin?\nAdmin này sẽ không quản lý được các admin khác nữa.`,
                                confirmText: 'Hạ quyền', ok: 'Đã hạ quyền về Admin' }) }
                          : { label: 'Nâng lên Super Admin',
                              onClick: () => run(() => api.patch(`/api/admins/${a.id}`, { is_superadmin: true }), {
                                confirm: `Nâng ${a.username} lên Super Admin?\nAdmin này sẽ thêm, sửa, khóa và xóa được các admin khác.`,
                                confirmText: 'Nâng quyền', ok: 'Đã nâng lên Super Admin' }) },
                        a.is_active
                          ? { label: 'Khóa admin', tone: 'warn',
                              onClick: () => run(() => api.patch(`/api/admins/${a.id}`, { is_active: false }), {
                                confirm: `Khóa admin ${a.username}?\nAdmin này sẽ không đăng nhập được cho tới khi mở khóa.`,
                                confirmText: 'Khóa admin', danger: true, ok: 'Đã khóa admin' }) }
                          : { label: 'Mở khóa admin', tone: 'ok',
                              onClick: () => run(() => api.patch(`/api/admins/${a.id}`, { is_active: true }), {
                                confirm: `Mở khóa admin ${a.username}? Admin này sẽ đăng nhập lại được.`,
                                confirmText: 'Mở khóa', ok: 'Đã mở khóa admin' }) },
                        { label: 'Xóa admin', tone: 'danger',
                          onClick: () => run(() => api.del(`/api/admins/${a.id}`), {
                            confirm: `Xóa admin ${a.username}? Không thể hoàn tác.`, confirmText: 'Xóa admin', danger: true, ok: 'Đã xóa admin' }) },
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
  const [busy, setBusy] = useState(false)
  const submit = async (e) => {
    e.preventDefault()
    setError('')
    setBusy(true)
    try {
      await api.patch(`/api/admins/${admin.id}`, { full_name: form.full_name || null, email: form.email.trim() })
      onSaved()
    } catch (err) {
      setError(err.message)
      setBusy(false)
    }
  }
  return (
    <Modal title={`Sửa admin ${admin.username}`} onClose={onClose}>
      <form onSubmit={submit}>
        <label>Họ tên<input value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} /></label>
        <label>Email khôi phục (bắt buộc, dùng cho “Quên mật khẩu?”)
          <input type="email" value={form.email} required onChange={(e) => setForm({ ...form, email: e.target.value })} />
        </label>
        {error && <div className="error" role="alert">{error}</div>}
        <div className="row end">
          <button type="button" className="btn ghost" onClick={onClose}>Hủy</button>
          <button className="btn primary" disabled={busy}>{busy ? 'Đang lưu...' : 'Lưu'}</button>
        </div>
      </form>
    </Modal>
  )
}

function ResetModal({ admin, onClose, onSaved }) {
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const submit = async (e) => {
    e.preventDefault()
    setError('')
    if (!passwordValid(password, admin.username)) return setError('Mật khẩu chưa đáp ứng yêu cầu bảo mật — xem các điều kiện bên dưới.')
    setBusy(true)
    try {
      await api.patch(`/api/admins/${admin.id}`, { password })
      onSaved()
    } catch (err) {
      setError(err.message)
      setBusy(false)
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
        {error && <div className="error" role="alert">{error}</div>}
        <div className="row end">
          <button type="button" className="btn ghost" onClick={onClose}>Hủy</button>
          <button className="btn primary" disabled={busy}>{busy ? 'Đang đặt lại...' : 'Đặt lại mật khẩu'}</button>
        </div>
      </form>
    </Modal>
  )
}
