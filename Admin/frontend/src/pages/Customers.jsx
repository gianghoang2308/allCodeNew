import { useEffect, useState } from 'react'
import { api, fmtDate } from '../api.js'
import Modal from '../Modal.jsx'
import { ask, Menu, notify } from '../ui.jsx'
import { contactErrors, normalizePhone } from '../validate.js'
import { cacheGet, cacheSet, useAutoLoad, useRefreshOnShow } from '../hooks.js'

export default function Customers({ active = true, onShowKeys }) {
  const [rows, setRows] = useState(() => cacheGet('users') ?? null)
  const [filters, setFilters] = useState({ search: '', status: '' })
  const [error, setError] = useState('')
  const [editing, setEditing] = useState(null) // {} = tao moi

  const load = async () => {
    try {
      const qs = new URLSearchParams(Object.entries(filters).filter(([, v]) => v)).toString()
      const data = await api.get(`/api/users?${qs}`)
      if (!qs) cacheSet('users', data)   // chi luu danh sach khong loc
      setRows(data)
      setError('')
    } catch (err) {
      setError(err.message)
    }
  }

  useAutoLoad(load, [filters], filters.search)
  useRefreshOnShow(active, load)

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
      <div className="header">
        <h1>Khách hàng</h1>
        <button className="btn primary" onClick={() => setEditing({})}>+ Thêm khách hàng</button>
      </div>

      <div className="filters">
        <input placeholder="Tìm tên, email, số điện thoại..." value={filters.search}
          onChange={(e) => setFilters({ ...filters, search: e.target.value })} />
        <select value={filters.status} onChange={(e) => setFilters({ ...filters, status: e.target.value })}>
          <option value="">Tất cả</option>
          <option value="active">Đang hoạt động</option>
          <option value="blocked">Đang bị khóa</option>
        </select>
      </div>

      {error && <div className="error">{error}</div>}

      <div className="card table-wrap">
        <table className="cards-mobile">
          <thead>
            <tr><th>Khách hàng</th><th>Liên hệ</th><th>Trạng thái</th><th>Key</th><th>Ngày tạo</th><th></th></tr>
          </thead>
          <tbody>
            {rows === null && <tr><td colSpan={6} className="muted center-text">Đang tải...</td></tr>}
            {rows?.length === 0 && <tr><td colSpan={6} className="muted center-text">Chưa có khách hàng</td></tr>}
            {rows?.map((u) => (
              <tr key={u.id}>
                <td className="card-title">
                  <div><b>{u.full_name}</b> {u.is_test && <span className="badge test">TEST</span>}</div>
                  {u.note && <div className="muted small ellipsis" title={u.note}>{u.note}</div>}
                </td>
                <td className="small" data-label="Liên hệ">
                  <div>{u.phone || <span className="muted">—</span>}</div>
                  <div className="muted">{u.email}</div>
                </td>
                <td data-label="Trạng thái">
                  {u.status === 'active'
                    ? <span className="badge st-active">Hoạt động</span>
                    : <span className="badge st-revoked">Đang khóa</span>}
                </td>
                <td data-label="Key">
                  <button className="btn sm link" onClick={() => onShowKeys(u)}>
                    {u.license_count} key{u.license_count ? ` (${u.active_license_count} hoạt động)` : ''}
                  </button>
                </td>
                <td className="small" data-label="Ngày tạo">{fmtDate(u.created_at)}</td>
                <td className="actions">
                  <div className="actions-row">
                    <button className="btn sm" onClick={() => setEditing(u)}>Sửa</button>
                    <Menu items={[
                      { label: 'Khóa khách hàng', tone: 'warn', hidden: u.status !== 'active',
                        onClick: () => act(() => api.patch(`/api/users/${u.id}`, { status: 'blocked' }),
                          `Khóa khách hàng ${u.full_name}? Tất cả key của khách sẽ không dùng được cho tới khi mở khóa.`, 'Đã khóa khách hàng') },
                      { label: 'Mở khóa', tone: 'ok', hidden: u.status === 'active',
                        onClick: () => act(() => api.patch(`/api/users/${u.id}`, { status: 'active' }), null, 'Đã mở khóa khách hàng') },
                      { label: 'Xóa khách hàng', tone: 'danger', disabled: u.license_count > 0,
                        title: u.license_count > 0 ? 'Khách còn key — xóa hoặc chuyển key trước' : '',
                        onClick: () => act(() => api.del(`/api/users/${u.id}`), `Xóa khách hàng ${u.full_name}?`, 'Đã xóa khách hàng') },
                    ]} />
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {editing && <UserModal user={editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); notify.ok('Đã lưu khách hàng'); load() }} />}
    </>
  )
}

function UserModal({ user, onClose, onSaved }) {
  const isNew = !user.id
  const [form, setForm] = useState({
    full_name: user.full_name || '', email: user.email || '', phone: user.phone || '', note: user.note || '',
  })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  const [touched, setTouched] = useState({})
  const errs = contactErrors(form)

  const submit = async (e) => {
    e.preventDefault()
    if (errs.phone || errs.email) {
      setTouched({ phone: true, email: true })
      setError(errs.phone || errs.email)
      return
    }
    setError('')
    setBusy(true)
    const body = { full_name: form.full_name, email: form.email.trim() || null, phone: normalizePhone(form.phone) || null,
                   note: form.note || null }
    try {
      if (isNew) await api.post('/api/users', body)
      else await api.patch(`/api/users/${user.id}`, body)
      onSaved()
    } catch (err) {
      setError(err.message)
      setBusy(false)
    }
  }

  return (
    <Modal title={isNew ? 'Thêm khách hàng' : `Sửa ${user.full_name}`} onClose={onClose}>
      <form onSubmit={submit}>
        <label>Tên khách hàng *<input required value={form.full_name} onChange={set('full_name')} /></label>
        <div className="grid2">
          <label>Số điện thoại<input value={form.phone} onChange={set('phone')} onBlur={() => setTouched({ ...touched, phone: true })}
            className={touched.phone && errs.phone ? 'invalid' : ''} inputMode="tel" placeholder="0912 345 678" />
            {touched.phone && errs.phone && <span className="field-error">{errs.phone}</span>}</label>
          <label>Email<input type="email" value={form.email} onChange={set('email')} onBlur={() => setTouched({ ...touched, email: true })}
            className={touched.email && errs.email ? 'invalid' : ''} placeholder="ten@gmail.com" />
            {touched.email && errs.email && <span className="field-error">{errs.email}</span>}</label>
        </div>
        <label>Ghi chú<textarea rows={2} value={form.note} onChange={set('note')} /></label>
        {error && <div className="error">{error}</div>}
        <div className="row end">
          <button type="button" className="btn ghost" onClick={onClose}>Hủy</button>
          <button className="btn primary" disabled={busy}>Lưu</button>
        </div>
      </form>
    </Modal>
  )
}
