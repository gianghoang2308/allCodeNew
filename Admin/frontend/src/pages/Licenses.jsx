import { useEffect, useRef, useState } from 'react'
import { cacheGet, cacheSet, useAutoLoad, useRefreshOnShow } from '../hooks.js'
import {
  api, copy, daysLeft, DURATIONS, EVENT_LABEL, fmtDate, fromLocalInput, isSingleMachine, LEGACY_PLANS, PLAN_LABEL, PLANS,
  PRODUCT_LABEL, PRODUCTS, toLocalInput,
} from '../api.js'
import Modal from '../Modal.jsx'
import { contactErrors, normalizePhone } from '../validate.js'

function licenseState(l) {
  if (l.status === 'revoked') return ['revoked', 'Đã thu hồi']
  if (l.status === 'locked') return ['locked', 'Đang khóa']
  if (l.expires_at && new Date(l.expires_at) <= new Date()) return ['expired', 'Hết hạn']
  if (!l.devices.length) return ['unused', 'Chưa kích hoạt']
  return ['active', 'Đang dùng']
}

function Expiry({ l }) {
  if (!l.expires_at) return <span>Vĩnh viễn</span>
  const left = daysLeft(l.expires_at)
  return (
    <>
      <div>{fmtDate(l.expires_at)}</div>
      <div className={`small ${left <= 0 ? 'text-red' : left <= 7 ? 'text-amber' : 'muted'}`}>
        {left > 0 ? `còn ${left} ngày` : 'đã hết hạn'}{l.duration_label === 'Tự đặt' ? ' · tự đặt hạn' : l.duration_label ? ` · gói ${l.duration_label}` : ''}
      </div>
    </>
  )
}

export function ProductBadge({ product }) {
  if (!product) return null
  return <span className={`badge prod-${product}`}>{PRODUCT_LABEL[product] || product}</span>
}

export default function Licenses({ me, active = true, userFilter, clearUserFilter }) {
  // Mo trang: hien ngay du lieu lan truoc (neu co) cua tool Zalo khong loc, roi tai lai ngam
  const [rows, setRows] = useState(() => cacheGet('lic:product=zalo')?.rows ?? null)
  const [stats, setStats] = useState(() => cacheGet('lic:product=zalo')?.stats ?? null)
  const [product, setProductState] = useState('zalo') // moi tab = 1 tool: zalo | sms | email
  const [filters, setFilters] = useState({ search: '', plan: '', status: '' })
  const [error, setError] = useState('')
  const [modal, setModal] = useState(null) // {type, license}
  const [created, setCreated] = useState(null)
  const cache = useRef({})      // ket qua da tai theo bo loc -> doi tool/quay lai hien ngay, tai lai ngam phia sau
  const latest = useRef('')     // bo qua ket qua cu tra ve muon (bam doi tool nhanh)

  const qs = (p = product) => new URLSearchParams(Object.entries({
    ...filters, plan: p === 'zalo' ? filters.plan : '', product: p, user_id: userFilter?.id || '',
  }).filter(([, v]) => v)).toString()

  const setProduct = (p) => {
    if (p === product) return
    const hit = cache.current[qs(p)] ?? cacheGet('lic:' + qs(p))
    setRows(hit?.rows ?? null)
    setStats(hit?.stats ?? null)
    setProductState(p)
  }

  const load = async () => {
    const key = qs()
    latest.current = key
    try {
      const [list, st] = await Promise.all([
        api.get(`/api/licenses?${key}`),
        api.get(`/api/licenses/stats?product=${product}`),
      ])
      cache.current[key] = { rows: list, stats: st }
      cacheSet('lic:' + key, cache.current[key])
      prefetchOtherTools()
      if (latest.current !== key) return
      setRows(list)
      setStats(st)
      setError('')
    } catch (err) {
      if (latest.current === key) setError(err.message)
    }
  }
  useRefreshOnShow(active, load)

  // Tai ngam san cac tool con lai (SMS, Email...) 1 lan sau lan tai dau -> bam doi tool la co ngay
  const prefetched = useRef(false)
  function prefetchOtherTools() {
    if (prefetched.current || filters.search || filters.plan || filters.status || userFilter) return
    prefetched.current = true
    PRODUCTS.map(([p]) => p).filter((p) => p !== product).forEach((p) => {
      const key = qs(p)
      Promise.all([api.get(`/api/licenses?${key}`), api.get(`/api/licenses/stats?product=${p}`)])
        .then(([list, st]) => {
          if (cache.current[key]) return   // nguoi dung da tu mo tool nay, co du lieu moi hon
          cache.current[key] = { rows: list, stats: st }
          cacheSet('lic:' + key, cache.current[key])
        })
        .catch(() => { /* tai ngam loi: khi bam vao tool se tai binh thuong */ })
    })
  }

  useAutoLoad(load, [filters, userFilter, product], filters.search)

  const act = async (fn, confirmMsg) => {
    if (confirmMsg && !confirm(confirmMsg)) return
    try {
      await fn()
      load()
    } catch (err) {
      alert(err.message)
    }
  }
  const open = (type, license) => setModal({ type, license })
  const done = () => { setModal(null); load() }

  return (
    <>
      <div className="header">
        <h1>Quản lý Key bản quyền</h1>
      </div>

      <div className="tool-tabs">
        {PRODUCTS.map(([v, l]) => (
          <button key={v} className={`tool-tab tool-${v} ${product === v ? 'active' : ''}`} onClick={() => setProduct(v)}>
            Tool {l}
            {stats?.by_product && <span className="tool-count">{stats.by_product[v] ?? 0}</span>}
          </button>
        ))}
      </div>

      <div className="header">
        <div className="muted">
          {isSingleMachine(product)
            ? <>Key {PRODUCT_LABEL[product]}: chỉ kích hoạt trên <b>1 máy</b>, máy đầu tiên được gắn cố định — sang máy khác phải mua key mới. Admin gỡ gắn máy được khi cần (vd khách cài lại Windows / đổi điện thoại).
              {product !== 'zalo' && <> Key máy tính chỉ dùng trên máy tính, key điện thoại chỉ dùng trong app điện thoại — <b>không dùng lẫn</b>.</>}</>
            : <>Key Zalo: gói Basic / Đồng / Bạc / Vàng, tối đa 3 máy — khách đăng xuất trong tool để chuyển máy.</>}
        </div>
        <div className="row">
          <button className="btn ghost" onClick={() => api.download(`/api/licenses/export?${qs()}`, `licenses_${product}.csv`).catch((e) => alert(e.message))}>Xuất CSV</button>
          <button className="btn primary" onClick={() => open('create')}>+ Tạo key {PRODUCT_LABEL[product]}</button>
        </div>
      </div>

      {stats && (
        <div className="stats">
          <Stat label="Tổng key" value={stats.total} />
          <Stat label="Còn hiệu lực" value={stats.active} tone="green" />
          <Stat label="Chưa kích hoạt" value={stats.unused} tone="blue" />
          <Stat label="Hết hạn" value={stats.expired} tone="amber" />
          <Stat label="Đang khóa" value={stats.locked} tone="purple" />
          <Stat label="Thu hồi" value={stats.revoked} tone="red" />
          <Stat label="Máy đang dùng" value={stats.devices} />
          {product === 'zalo' && (
            <Stat label="Thử / 1T / 3T / 6T / 1N / VV" value={PLANS.map(([p]) => stats.by_plan[p] ?? 0).join(' / ')} />
          )}
        </div>
      )}

      <div className="filters">
        {userFilter && (
          <span className="chip">Khách: <b>{userFilter.full_name}</b> <button className="btn ghost sm" onClick={clearUserFilter}>✕</button></span>
        )}
        <input placeholder="Tìm key, khách hàng, email, SĐT, mã máy, tên máy..." value={filters.search}
          onChange={(e) => setFilters({ ...filters, search: e.target.value })} />
        {product === 'zalo' && (
          <select value={filters.plan} onChange={(e) => setFilters({ ...filters, plan: e.target.value })}>
            <option value="">Tất cả gói</option>
            {[...PLANS, ...LEGACY_PLANS].map(([v]) => <option key={v} value={v}>{PLAN_LABEL[v]}</option>)}
          </select>
        )}
        <select value={filters.status} onChange={(e) => setFilters({ ...filters, status: e.target.value })}>
          <option value="">Tất cả trạng thái</option>
          <option value="active">Còn hiệu lực</option>
          <option value="unused">Chưa kích hoạt</option>
          <option value="expired">Hết hạn</option>
          <option value="locked">Đang khóa</option>
          <option value="revoked">Đã thu hồi</option>
        </select>
      </div>

      {error && <div className="error">{error}</div>}

      <div className="card table-wrap">
        <table>
          <thead>
            <tr>
              <th>Key</th><th>Gói</th><th>Khách hàng</th><th>Trạng thái</th><th>Hết hạn</th>
              <th>Máy kích hoạt</th><th>Tạo bởi</th><th></th>
            </tr>
          </thead>
          <tbody>
            {rows === null && <tr><td colSpan={8} className="muted center-text">Đang tải...</td></tr>}
            {rows?.length === 0 && <tr><td colSpan={8} className="muted center-text">Không có key nào</td></tr>}
            {rows?.map((l) => {
              const [cls, label] = licenseState(l)
              const reason = l.status === 'locked' ? l.lock_reason : l.status === 'revoked' ? l.revoke_reason : null
              const single = isSingleMachine(l.product)
              return (
                <tr key={l.id} className={l.status === 'revoked' ? 'dim' : ''}>
                  <td>
                    <code className="key" title="Bấm để copy" onClick={() => copy(l.license_key)}>{l.license_key}</code>
                    {l.is_test && <span className="badge test">TEST</span>}
                    {l.note && <div className="muted small ellipsis" title={l.note}>{l.note}</div>}
                  </td>
                  <td className="nowrap">
                    <ProductBadge product={l.product} />{' '}
                    {single
                      ? <span className="muted small">1 máy cố định</span>
                      : <><span className={`badge plan-${l.plan}`}>{PLAN_LABEL[l.plan]}</span> <span className="muted small">{l.max_accounts} TK</span></>}
                  </td>
                  <td>
                    <div>{l.user.full_name} {l.user.status === 'blocked' && <span className="badge st-revoked">Khách bị khóa</span>}</div>
                    <div className="muted small">{[l.user.phone, l.user.email].filter(Boolean).join(' · ')}</div>
                  </td>
                  <td>
                    <span className={`badge st-${cls}`}>{label}</span>
                    {reason && <div className="muted small ellipsis" title={reason}>{reason}</div>}
                  </td>
                  <td className="nowrap"><Expiry l={l} /></td>
                  <td>
                    <div className="muted small">
                      {single
                        ? (l.bound_machine_id ? <span title={`Gắn từ ${fmtDate(l.bound_at)}\nMã máy: ${l.bound_machine_id}`}>🔒 Gắn cố định 1 máy</span> : 'Chưa kích hoạt · 1 máy')
                        : `${l.devices.length}/${l.max_devices} máy`}
                    </div>
                    {l.devices.map((d) => (
                      <div key={d.id} className="small device"
                        title={`Mã máy: ${d.machine_id}\nKích hoạt: ${fmtDate(d.activated_at)}\nHoạt động gần nhất: ${fmtDate(d.last_seen_at)}\nIP: ${d.last_ip || ''}`}>
                        <span>{d.device_name || <code>{d.machine_id.slice(0, 10)}…</code>}</span>
                        {(
                          <button className="btn xs ghost" title={single ? 'Gỡ gắn máy' : 'Gỡ máy này'}
                            onClick={() => act(() => api.del(`/api/licenses/${l.id}/devices/${d.id}`), single
                              ? `Gỡ gắn máy "${d.device_name || d.machine_id}" khỏi key ${PRODUCT_LABEL[l.product]}?\nKey sẽ kích hoạt được trên 1 máy MỚI. Chỉ làm khi khách cài lại Windows / đổi máy có lý do chính đáng.`
                              : `Gỡ máy "${d.device_name || d.machine_id}" khỏi key? Slot sẽ trống cho máy khác.`)}>✕</button>
                        )}
                      </div>
                    ))}
                    {single && l.bound_machine_id && !l.devices.length && (
                      <button className="btn xs ghost" onClick={() => act(() => api.post(`/api/licenses/${l.id}/unbind`), `Gỡ gắn máy khỏi key ${l.license_key}? Key sẽ kích hoạt được trên 1 máy mới.`)}>Gỡ gắn máy</button>
                    )}
                  </td>
                  <td className="small">
                    <div>{l.created_by_username || '—'}</div>
                    <div className="muted">{fmtDate(l.created_at)}</div>
                  </td>
                  <td className="actions">
                    <button className="btn sm" onClick={() => open('logs', l)}>Lịch sử</button>
                    {l.status !== 'revoked' && <button className="btn sm" onClick={() => open('edit', l)}>Sửa</button>}
                    {l.status !== 'revoked' && l.expires_at && <button className="btn sm" onClick={() => open('renew', l)}>Gia hạn</button>}
                    {l.status === 'active' && <button className="btn sm warn" onClick={() => open('lock', l)}>Khóa</button>}
                    {l.status === 'locked' && <button className="btn sm ok" onClick={() => act(() => api.post(`/api/licenses/${l.id}/unlock`), `Mở khóa key ${l.license_key}?`)}>Mở khóa</button>}
                    {!single && l.devices.length > 1 && (
                      <button className="btn sm" onClick={() => act(() => api.post(`/api/licenses/${l.id}/reset-devices`), `Gỡ TẤT CẢ ${l.devices.length} máy khỏi key?`)}>Reset máy</button>
                    )}
                    {l.status !== 'revoked' && <button className="btn sm danger" onClick={() => open('revoke', l)}>Thu hồi</button>}
                    <button className="btn sm danger" title="Xóa hẳn key (lịch sử vẫn giữ)"
                      onClick={() => act(() => api.del(`/api/licenses/${l.id}`), `Xóa vĩnh viễn key ${l.license_key}? Không thể hoàn tác.`)}>Xóa</button>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>

      {modal?.type === 'create' && (
        <CreateModal defaultUser={userFilter} product={product} onClose={() => setModal(null)} onCreated={(list) => { setCreated(list); done() }} />
      )}
      {modal?.type === 'edit' && <EditModal license={modal.license} onClose={() => setModal(null)} onSaved={done} />}
      {modal?.type === 'renew' && <RenewModal license={modal.license} onClose={() => setModal(null)} onSaved={done} />}
      {modal?.type === 'lock' && <ReasonModal kind="lock" license={modal.license} onClose={() => setModal(null)} onSaved={done} />}
      {modal?.type === 'revoke' && <ReasonModal kind="revoke" license={modal.license} onClose={() => setModal(null)} onSaved={done} />}
      {modal?.type === 'logs' && <LogsModal license={modal.license} onClose={() => setModal(null)} />}
      {created && <CreatedModal keys={created} onClose={() => setCreated(null)} />}
    </>
  )
}

function Stat({ label, value, tone }) {
  return (
    <div className={`stat ${tone || ''}`}>
      <div className="stat-value">{value}</div>
      <div className="muted small">{label}</div>
    </div>
  )
}

function useSubmit(fn) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const submit = async (e) => {
    e?.preventDefault()
    setBusy(true)
    setError('')
    try {
      await fn()
    } catch (err) {
      setError(err.message)
      setBusy(false)
    }
  }
  return { submit, error, busy }
}

function UserPicker({ value, onChange, activeOnly }) {
  const [users, setUsers] = useState([])
  useEffect(() => { api.get(activeOnly ? '/api/users?status=active' : '/api/users').then(setUsers).catch(() => {}) }, [])
  return (
    <select value={value} onChange={(e) => onChange(e.target.value)} required>
      <option value="">— Chọn khách hàng —</option>
      {users.map((u) => (
        <option key={u.id} value={u.id}>{u.full_name}{u.phone ? ` · ${u.phone}` : ''}{u.email ? ` · ${u.email}` : ''}</option>
      ))}
    </select>
  )
}

function expiryPreview(days, from = new Date()) {
  if (!days) return 'Vĩnh viễn'
  return fmtDate(new Date(from.getTime() + Number(days) * 86400000))
}

function CreateModal({ defaultUser, product, onClose, onCreated }) {
  const [mode, setMode] = useState(defaultUser ? 'existing' : 'new')
  const [form, setForm] = useState({
    product, plan: 'month1', max_accounts: '', quantity: 1, duration_days: '30', user_id: defaultUser?.id || '',
    full_name: '', email: '', phone: '', note: '',
  })
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  const single = isSingleMachine(form.product)
  // Key Zalo: thoi han di theo goi; key SMS/Email: chon thoi han (co dung thu 1 ngay)
  const zaloPlan = PLANS.find(([v]) => v === form.plan)
  const days = single ? form.duration_days : zaloPlan[2]
  const custom = !single && zaloPlan[3] === null
  const [touched, setTouched] = useState({})
  const errs = mode === 'new' ? contactErrors(form) : {}
  const { submit, error, busy } = useSubmit(async () => {
    if (errs.phone || errs.email) {
      setTouched({ phone: true, email: true })
      throw new Error(errs.phone || errs.email)
    }
    const body = {
      product: form.product,
      plan: single ? null : form.plan,
      quantity: Number(form.quantity),
      duration_days: days ? Number(days) : null,
      max_accounts: custom ? Number(form.max_accounts) : null,
      note: form.note || null,
    }
    if (mode === 'existing') body.user_id = Number(form.user_id)
    else body.new_user = { full_name: form.full_name, email: form.email.trim() || null, phone: normalizePhone(form.phone) || null }
    onCreated(await api.post('/api/licenses', body))
  })

  return (
    <Modal title={`Tạo key Tool ${PRODUCT_LABEL[product]}`} onClose={onClose}>
      <form onSubmit={submit}>
        <div className="seg">
          <button type="button" className={mode === 'new' ? 'active' : ''} onClick={() => setMode('new')}>Khách hàng mới</button>
          <button type="button" className={mode === 'existing' ? 'active' : ''} onClick={() => setMode('existing')}>Khách có sẵn</button>
        </div>
        {mode === 'existing' ? (
          <label>Khách hàng<UserPicker activeOnly value={form.user_id} onChange={(v) => setForm({ ...form, user_id: v })} /></label>
        ) : (
          <>
            <label>Tên khách hàng *<input required value={form.full_name} onChange={set('full_name')} /></label>
            <div className="grid2">
              <label>Số điện thoại<input value={form.phone} onChange={set('phone')} onBlur={() => setTouched({ ...touched, phone: true })}
                className={touched.phone && errs.phone ? 'invalid' : ''} inputMode="tel" placeholder="0912 345 678" />
                {touched.phone && errs.phone && <span className="field-error">{errs.phone}</span>}</label>
              <label>Email<input type="email" value={form.email} onChange={set('email')} onBlur={() => setTouched({ ...touched, email: true })}
                className={touched.email && errs.email ? 'invalid' : ''} placeholder="ten@gmail.com" />
                {touched.email && errs.email && <span className="field-error">{errs.email}</span>}</label>
            </div>
          </>
        )}
        {!single && (
          <label>Gói
            <select value={form.plan} onChange={set('plan')}>
              {PLANS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select>
          </label>
        )}
        {custom && (
          <label>Số tài khoản Zalo tối đa *
            <input type="number" required min={1} max={1000} value={form.max_accounts} onChange={set('max_accounts')} />
          </label>
        )}
        <div className="grid2">
          {single ? (
            <label>Thời hạn
              <select value={form.duration_days} onChange={set('duration_days')}>
                {DURATIONS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </select>
            </label>
          ) : <div />}
          <label>Số lượng key
            <input type="number" min={1} max={100} value={form.quantity} onChange={set('quantity')} />
          </label>
        </div>
        <div className="hint">
          Hết hạn: <b>{expiryPreview(days)}</b> (tính từ lúc tạo key) ·{' '}
          {single
            ? <><b>chỉ 1 máy</b> — gắn cố định vào máy kích hoạt đầu tiên, sang máy khác phải mua key mới</>
            : 'tối đa 3 máy / key'}
        </div>
        <label>Ghi chú<textarea rows={2} value={form.note} onChange={set('note')} /></label>
        {error && <div className="error">{error}</div>}
        <div className="row end">
          <button type="button" className="btn ghost" onClick={onClose}>Hủy</button>
          <button className="btn primary" disabled={busy}>{busy ? 'Đang tạo...' : 'Tạo key'}</button>
        </div>
      </form>
    </Modal>
  )
}

function CreatedModal({ keys, onClose }) {
  const all = keys.map((k) => k.license_key).join('\n')
  const [copied, setCopied] = useState(false)
  const k = keys[0]
  return (
    <Modal title={`Đã tạo ${keys.length} key ${PRODUCT_LABEL[k.product]}${isSingleMachine(k.product) ? ' (1 máy)' : ` ${PLAN_LABEL[k.plan]}`}`} onClose={onClose}>
      <div className="hint">Khách: <b>{k.user.full_name}</b> · Hết hạn: <b>{k.expires_at ? fmtDate(k.expires_at) : 'Vĩnh viễn'}</b></div>
      <textarea className="keys-box" readOnly rows={Math.min(keys.length, 10)} value={all} />
      <div className="row end">
        <button className="btn primary" onClick={() => { copy(all); setCopied(true) }}>{copied ? 'Đã copy ✓' : 'Copy tất cả'}</button>
        <button className="btn ghost" onClick={onClose}>Đóng</button>
      </div>
    </Modal>
  )
}

function EditModal({ license, onClose, onSaved }) {
  const initialExpiry = toLocalInput(license.expires_at)
  const [form, setForm] = useState({
    plan: license.plan,
    max_accounts: String(license.max_accounts),
    user_id: String(license.user.id),
    note: license.note || '',
    expires_at: initialExpiry,
    permanent: !license.expires_at,
  })
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  const single = isSingleMachine(license.product)
  const { submit, error, busy } = useSubmit(async () => {
    await api.patch(`/api/licenses/${license.id}`, {
      plan: single ? null : form.plan,
      max_accounts: !single && form.plan === 'lifetime' ? Number(form.max_accounts) : null,
      user_id: Number(form.user_id),
      note: form.note,
      // Chi gui han moi khi admin thuc su doi (o nhap chi co den phut -> gui lai se cat mat giay
      // va sinh log "Gia han" gia moi lan sua ghi chu)
      expires_at: !form.permanent && form.expires_at !== initialExpiry ? fromLocalInput(form.expires_at) : null,
      clear_expiry: form.permanent && !!license.expires_at,
    })
    onSaved()
  })

  return (
    <Modal title={`Sửa key ${PRODUCT_LABEL[license.product]} ${license.license_key}`} onClose={onClose}>
      <form onSubmit={submit}>
        <label>Khách hàng<UserPicker value={form.user_id} onChange={(v) => setForm({ ...form, user_id: v })} /></label>
        {!single && (
          <label>Gói
            <select value={form.plan} onChange={set('plan')}>
              {PLANS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              {/* key goi cu: giu duoc goi dang dung, khong doi sang goi cu khac */}
              {LEGACY_PLANS.filter(([v]) => v === license.plan).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select>
          </label>
        )}
        {!single && form.plan === 'lifetime' && (
          <label>Số tài khoản Zalo tối đa *
            <input type="number" required min={1} max={1000} value={form.max_accounts} onChange={set('max_accounts')} />
          </label>
        )}
        {!single && form.plan !== license.plan && (
          <div className="hint">Đổi gói chỉ đổi số tài khoản Zalo. Hạn dùng giữ nguyên — sửa ở ô "Hết hạn" bên dưới nếu cần.</div>
        )}
        <label>Hết hạn
          <input type="datetime-local" value={form.expires_at} disabled={form.permanent} required={!form.permanent}
            onChange={set('expires_at')} />
        </label>
        <label className="check">
          <input type="checkbox" checked={form.permanent} onChange={(e) => setForm({ ...form, permanent: e.target.checked })} />
          Vĩnh viễn (không hết hạn)
        </label>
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

function RenewModal({ license, onClose, onSaved }) {
  const [days, setDays] = useState('30')
  const base = new Date(Math.max(new Date(license.expires_at), new Date()))
  const { submit, error, busy } = useSubmit(async () => {
    await api.post(`/api/licenses/${license.id}/renew`, { days: Number(days) })
    onSaved()
  })
  return (
    <Modal title={`Gia hạn key ${license.license_key}`} onClose={onClose}>
      <form onSubmit={submit}>
        <div className="hint">Hạn hiện tại: <b>{fmtDate(license.expires_at)}</b></div>
        <label>Thêm
          <select value={days} onChange={(e) => setDays(e.target.value)}>
            {DURATIONS.filter(([v]) => v).map(([v, l]) => <option key={v} value={v}>{v === '1' ? '1 ngày' : l}</option>)}
          </select>
        </label>
        <div className="hint">Hạn mới: <b>{expiryPreview(days, base)}</b></div>
        {error && <div className="error">{error}</div>}
        <div className="row end">
          <button type="button" className="btn ghost" onClick={onClose}>Hủy</button>
          <button className="btn primary" disabled={busy}>Gia hạn</button>
        </div>
      </form>
    </Modal>
  )
}

function ReasonModal({ kind, license, onClose, onSaved }) {
  const [reason, setReason] = useState('')
  const revoke = kind === 'revoke'
  const { submit, error, busy } = useSubmit(async () => {
    await api.post(`/api/licenses/${license.id}/${kind}`, { reason: reason || null })
    onSaved()
  })
  return (
    <Modal title={`${revoke ? 'Thu hồi' : 'Khóa'} key ${license.license_key}`} onClose={onClose}>
      <form onSubmit={submit}>
        <div className={revoke ? 'error' : 'hint'}>
          {revoke
            ? '⚠️ Thu hồi là VĨNH VIỄN: key bị vô hiệu, tất cả máy bị gỡ và không thể mở lại.'
            : 'Khóa tạm thời: khách không dùng được key cho tới khi bạn bấm Mở khóa. Máy đã kích hoạt được giữ nguyên.'}
        </div>
        <label>Lý do (khách sẽ thấy khi bị khóa)
          <textarea rows={2} value={reason} onChange={(e) => setReason(e.target.value)} placeholder={revoke ? 'Vd: Hoàn tiền' : 'Vd: Chưa thanh toán'} />
        </label>
        {error && <div className="error">{error}</div>}
        <div className="row end">
          <button type="button" className="btn ghost" onClick={onClose}>Hủy</button>
          <button className={revoke ? 'btn danger-solid' : 'btn primary'} disabled={busy}>{revoke ? 'Thu hồi vĩnh viễn' : 'Khóa key'}</button>
        </div>
      </form>
    </Modal>
  )
}

export function LogTable({ logs, showKey }) {
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr><th>Thời gian</th><th>Sự kiện</th>{showKey && <th>Key</th>}<th>Máy</th><th>IP</th><th>Chi tiết</th></tr>
        </thead>
        <tbody>
          {logs.length === 0 && <tr><td colSpan={showKey ? 6 : 5} className="muted center-text">Chưa có lịch sử</td></tr>}
          {logs.map((g) => (
            <tr key={g.id}>
              <td className="nowrap small">{fmtDate(g.created_at)}</td>
              <td className="nowrap"><span className={`badge ev ${g.success ? 'ev-ok' : 'ev-fail'}`}>{g.success ? '✓' : '✗'} {EVENT_LABEL[g.event] || g.event}</span></td>
              {showKey && <td className="nowrap"><ProductBadge product={g.product} /> <code className="small">{g.license_key}</code></td>}
              <td className="small" title={g.machine_id || ''}>{g.machine_id ? `${g.machine_id.slice(0, 12)}…` : ''}</td>
              <td className="small">{g.ip || ''}</td>
              <td className="small">{g.message}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function LogsModal({ license, onClose }) {
  const [logs, setLogs] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => { api.get(`/api/licenses/${license.id}/logs`).then(setLogs).catch((e) => setError(e.message)) }, [])
  return (
    <Modal wide title={`Lịch sử key ${license.license_key}`} onClose={onClose}>
      {error && <div className="error">{error}</div>}
      {logs ? <LogTable logs={logs} /> : <div className="muted">Đang tải...</div>}
    </Modal>
  )
}
