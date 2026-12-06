// Thanh phan giao dien dung chung: thong bao goc man hinh (toast), hop xac nhan, menu "⋯", che do sang/toi,
// trang thai tai/loi/rong cho bang, bieu tuong SVG.
// Goi tu bat ky dau: notify.ok('...'), notify.error('...'), await ask('Xóa key?', { danger: true, confirmText: 'Xóa key' })
import { useEffect, useRef, useState } from 'react'

let pushToast = null
let pushAsk = null

export const notify = {
  ok: (msg) => pushToast?.({ msg, type: 'ok' }),
  error: (msg) => pushToast?.({ msg, type: 'error' }),
}

/** Hop xac nhan thay confirm() cua trinh duyet. Tra ve Promise<boolean>.
 *  confirmText: chu tren nut xac nhan (ghi dung viec se lam, vd "Xóa key"). */
export function ask(message, { danger = false, confirmText, okText } = {}) {
  const text = confirmText || okText || 'Đồng ý'
  if (!pushAsk) return Promise.resolve(window.confirm(message))
  return new Promise((resolve) => pushAsk({ message, danger, okText: text, resolve }))
}

/** Thao tac 1 nut: (hoi xac nhan) -> goi API -> toast ket qua -> tai lai.
 *  opts: { confirm, confirmText, danger, ok = 'Đã cập nhật', after } */
export async function runAction(fn, { confirm, confirmText, danger = false, ok = 'Đã cập nhật', after } = {}) {
  if (confirm && !(await ask(confirm, { danger, confirmText }))) return false
  try {
    await fn()
    notify.ok(ok)
    after?.()
    return true
  } catch (err) {
    notify.error(err.message)
    return false
  }
}

// ---- Giu focus trong hop thoai: Tab/Shift+Tab xoay vong, mo thi focus vao trong, dong thi tra focus ve cho cu
const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'

export function useFocusTrap(ref, { initial } = {}) {
  useEffect(() => {
    const box = ref.current
    if (!box) return
    const prev = document.activeElement
    // autoFocus cua React da chay truoc -> giu nguyen; neu chua thi focus o nhap dau tien / phan tu chi dinh / chinh hop
    if (!box.contains(document.activeElement)) {
      const target = (initial && box.querySelector(initial))
        || box.querySelector('input:not([disabled]):not([type="hidden"]):not([readonly]), select:not([disabled]), textarea:not([disabled]):not([readonly])')
        || box
      target.focus()
    }
    const onKey = (e) => {
      if (e.key !== 'Tab') return
      const items = [...box.querySelectorAll(FOCUSABLE)].filter((el) => el.offsetParent !== null || el === document.activeElement)
      if (!items.length) { e.preventDefault(); return }
      const first = items[0], last = items[items.length - 1]
      if (e.shiftKey && (document.activeElement === first || !box.contains(document.activeElement))) { e.preventDefault(); last.focus() }
      else if (!e.shiftKey && (document.activeElement === last || !box.contains(document.activeElement))) { e.preventDefault(); first.focus() }
    }
    box.addEventListener('keydown', onKey)
    return () => {
      box.removeEventListener('keydown', onKey)
      if (prev && document.contains(prev)) prev.focus?.()
    }
  }, [])
}

function Toast({ t, onClose }) {
  // Tu dong an; re chuot vao thi tam dung dem gio
  const left = useRef(t.type === 'error' ? 6000 : 3000)
  const started = useRef(0)
  const timer = useRef(null)
  const holds = useRef(0)   // so ly do dang giu (re chuot, focus) -> chi chay lai khi het ca hai
  const start = () => { started.current = Date.now(); timer.current = setTimeout(onClose, Math.max(left.current, 800)) }
  const pause = () => { if (holds.current++ === 0) { clearTimeout(timer.current); left.current -= Date.now() - started.current } }
  const resume = () => { if (--holds.current <= 0) { holds.current = 0; start() } }
  useEffect(() => { start(); return () => clearTimeout(timer.current) }, [])
  const error = t.type === 'error'
  return (
    <div className={`toast toast-${t.type}`} role={error ? 'alert' : undefined}
      onMouseEnter={pause} onMouseLeave={resume} onFocus={pause} onBlur={resume}>
      <span className="toast-icon" aria-hidden="true"><Icon name={error ? 'alert' : 'check'} size={16} /></span>
      <span className="toast-msg">{t.msg}</span>
      <button type="button" className="toast-close" aria-label="Đóng thông báo" onClick={onClose}>✕</button>
    </div>
  )
}

function ConfirmDialog({ dialog, onClose }) {
  const box = useRef(null)
  useFocusTrap(box, { initial: '.confirm-ok' })
  useEffect(() => {
    // Esc o bat ky dau khi hop dang mo; chan khong cho Modal phia sau cung nhan Esc
    const onKey = (e) => { if (e.key === 'Escape') { e.stopPropagation(); e.preventDefault(); onClose(false) } }
    window.addEventListener('keydown', onKey, true)
    return () => window.removeEventListener('keydown', onKey, true)
  }, [])
  return (
    <div className="modal-bg" onMouseDown={(e) => e.target === e.currentTarget && onClose(false)}>
      <div ref={box} tabIndex={-1} className="card modal confirm" role="alertdialog" aria-modal="true" aria-describedby="confirm-msg">
        <p id="confirm-msg">{dialog.message}</p>
        <div className="row end">
          <button type="button" className="btn ghost" onClick={() => onClose(false)}>Hủy</button>
          <button type="button" className={`confirm-ok ${dialog.danger ? 'btn danger-solid' : 'btn primary'}`} onClick={() => onClose(true)}>
            {dialog.okText}
          </button>
        </div>
      </div>
    </div>
  )
}

/** Gan 1 lan trong App: noi hien toast + hop xac nhan. */
export function UiHost() {
  const [toasts, setToasts] = useState([])
  const [dialog, setDialog] = useState(null)

  useEffect(() => {
    let seq = 0
    pushToast = (t) => setToasts((list) => [...list.slice(-3), { ...t, id: ++seq }])
    pushAsk = setDialog
    return () => { pushToast = null; pushAsk = null }
  }, [])

  const remove = (id) => setToasts((list) => list.filter((x) => x.id !== id))
  const close = (answer) => { dialog.resolve(answer); setDialog(null) }

  return (
    <>
      {/* vung thong bao luon co san -> trinh doc man hinh doc toast thanh cong; toast loi tu doc ngay (role=alert) */}
      <div className="toasts" role="status" aria-live="polite">
        {toasts.map((t) => <Toast key={t.id} t={t} onClose={() => remove(t.id)} />)}
      </div>
      {dialog && <ConfirmDialog dialog={dialog} onClose={close} />}
    </>
  )
}

/** Menu "⋯": items = [{ label, onClick, tone: 'danger'|'warn'|'ok', hidden, disabled, title }] */
export function Menu({ items, label = 'Thêm thao tác' }) {
  // pos != null = dang mo. Menu dat position: fixed theo vi tri nut -> khong bi bang (overflow) cat mat
  const [pos, setPos] = useState(null)
  const btn = useRef(null)
  const list = useRef(null)
  const close = (refocus) => { setPos(null); if (refocus) btn.current?.focus() }
  useEffect(() => {
    if (!pos) return
    // mo menu -> focus vao muc dau (hoac muc cuoi khi mo bang phim mui ten len)
    const els = list.current?.querySelectorAll('.menu-item:not(:disabled)')
    els?.[pos.focusLast ? els.length - 1 : 0]?.focus({ preventScroll: true })
    const off = (e) => { if (!list.current?.contains(e.target) && !btn.current?.contains(e.target)) close() }
    const onScroll = (e) => { if (!list.current?.contains(e.target)) close() }
    const onResize = () => close()
    document.addEventListener('mousedown', off)
    window.addEventListener('scroll', onScroll, true)
    window.addEventListener('resize', onResize)
    return () => {
      document.removeEventListener('mousedown', off)
      window.removeEventListener('scroll', onScroll, true)
      window.removeEventListener('resize', onResize)
    }
  }, [pos])
  const shown = items.filter((i) => !i.hidden)
  if (!shown.length) return null
  const open = (focusLast) => {
    const r = btn.current.getBoundingClientRect()
    const height = shown.length * 36 + 10
    const up = r.bottom + height + 8 > window.innerHeight && r.top > height   // het cho phia duoi -> mo len tren
    setPos({ right: window.innerWidth - r.right, ...(up ? { bottom: window.innerHeight - r.top + 4 } : { top: r.bottom + 4 }), focusLast })
  }
  const onBtnKey = (e) => {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); open(e.key === 'ArrowUp') }
  }
  const onListKey = (e) => {
    const els = [...list.current.querySelectorAll('.menu-item:not(:disabled)')]
    const i = els.indexOf(document.activeElement)
    const go = (n) => { e.preventDefault(); els[(n + els.length) % els.length]?.focus({ preventScroll: true }) }
    if (e.key === 'ArrowDown') go(i + 1)
    else if (e.key === 'ArrowUp') go(i - 1)
    else if (e.key === 'Home') go(0)
    else if (e.key === 'End') go(els.length - 1)
    else if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(true) }
    else if (e.key === 'Tab') close()
  }
  return (
    <div className="menu">
      <button ref={btn} type="button" className="btn sm icon" aria-label={label} title={label} aria-haspopup="menu" aria-expanded={!!pos}
        onClick={() => (pos ? close() : open())} onKeyDown={onBtnKey}>⋯</button>
      {pos && (
        <div ref={list} className="menu-list" role="menu" aria-label={label} onKeyDown={onListKey}
          style={{ position: 'fixed', right: pos.right, top: pos.top, bottom: pos.bottom }}>
          {shown.map((i) => (
            <button key={i.label} type="button" role="menuitem" tabIndex={-1} className={`menu-item ${i.tone || ''}`} disabled={i.disabled} title={i.title}
              onClick={() => { close(true); i.onClick() }}>{i.label}</button>
          ))}
        </div>
      )}
    </div>
  )
}

/** Dong trang thai trong <tbody>: dang tai / loi tai (+ Thử lại) / rong / khong khop bo loc (+ Xóa bộ lọc).
 *  Tra ve null khi da co du lieu. */
export function TableStatus({ cols, rows, error, onRetry, filtered, onClearFilters, empty = 'Chưa có dữ liệu' }) {
  let body = null
  if (rows === null || rows === undefined) {
    body = error
      ? <StatusBlock error={error} onRetry={onRetry} />
      : <span className="muted">Đang tải...</span>
  } else if (rows.length === 0) {
    body = filtered
      ? <><span className="muted">Không có kết quả phù hợp với bộ lọc.</span>{' '}
        {onClearFilters && <button type="button" className="btn sm" onClick={onClearFilters}>Xóa bộ lọc</button>}</>
      : <span className="muted">{empty}</span>
  }
  if (!body) return null
  return <tr className="status-row"><td colSpan={cols} className="center-text">{body}</td></tr>
}

/** Khoi bao loi tai + nut Thử lại (dung trong bang hoac ngoai bang). */
export function StatusBlock({ error, onRetry }) {
  return (
    <div className="load-error" role="alert">
      <span>Không tải được dữ liệu: {error}</span>
      {onRetry && <button type="button" className="btn sm" onClick={onRetry}>Thử lại</button>}
    </div>
  )
}

/** Loi khi tai lai (da co du lieu cu tren man hinh): bao loi + Thử lại, khong xoa bang. */
export function RefreshError({ error, onRetry }) {
  if (!error) return null
  return (
    <div className="error row-between" role="alert">
      <span>Không tải lại được: {error} — đang hiện dữ liệu cũ.</span>
      {onRetry && <button type="button" className="btn sm" onClick={onRetry}>Thử lại</button>}
    </div>
  )
}

/** "Hiện N kết quả" duoi thanh loc. */
export function ResultCount({ rows, children }) {
  if (!rows) return null
  return <div className="result-count muted small" aria-live="polite">{children ?? `Hiện ${rows.length} kết quả`}</div>
}

// ---- Bieu tuong SVG (khong dung emoji)
const PATHS = {
  key: <><circle cx="8" cy="15" r="4" /><path d="M10.8 12.2 20 3m-4 4 3 3m-5-1 2 2" /></>,
  lock: <><rect x="5" y="11" width="14" height="10" rx="2" /><path d="M8 11V7a4 4 0 0 1 8 0v4" /></>,
  alert: <><path d="M12 3 2 20h20L12 3z" /><path d="M12 10v4m0 3h.01" /></>,
  check: <path d="M5 12.5 10 17l9-10" />,
  menu: <path d="M4 6h16M4 12h16M4 18h16" />,
  sun: <><circle cx="12" cy="12" r="4" /><path d="M12 2v2m0 16v2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4M2 12h2m16 0h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" /></>,
  moon: <path d="M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5z" />,
  refresh: <><path d="M20 11a8 8 0 0 0-14.6-4.5M4 4v4h4" /><path d="M4 13a8 8 0 0 0 14.6 4.5M20 20v-4h-4" /></>,
  mail: <><rect x="3" y="5" width="18" height="14" rx="2" /><path d="m3 7 9 6 9-6" /></>,
}
export function Icon({ name, size = 18 }) {
  return (
    <svg className="ico" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
      {PATHS[name]}
    </svg>
  )
}

// ---- Che do sang / toi: mac dinh theo may, nho lua chon trong localStorage
const THEME_KEY = 'admin-theme'
export function initTheme() {
  const saved = localStorage.getItem(THEME_KEY)
  const dark = saved ? saved === 'dark' : window.matchMedia?.('(prefers-color-scheme: dark)').matches
  document.documentElement.dataset.theme = dark ? 'dark' : 'light'
}
export function useTheme() {
  const [theme, setTheme] = useState(() => document.documentElement.dataset.theme || 'light')
  const toggle = () => {
    const next = theme === 'dark' ? 'light' : 'dark'
    document.documentElement.dataset.theme = next
    localStorage.setItem(THEME_KEY, next)
    setTheme(next)
  }
  return [theme, toggle]
}
