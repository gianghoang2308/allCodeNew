// Thanh phan giao dien dung chung: thong bao goc man hinh (toast), hop xac nhan, menu "⋯", che do sang/toi.
// Goi tu bat ky dau: notify.ok('...'), notify.error('...'), await ask('Xóa key?', { danger: true })
import { useEffect, useRef, useState } from 'react'

let pushToast = null
let pushAsk = null

export const notify = {
  ok: (msg) => pushToast?.({ msg, type: 'ok' }),
  error: (msg) => pushToast?.({ msg, type: 'error' }),
}

/** Hop xac nhan thay confirm() cua trinh duyet. Tra ve Promise<boolean>. */
export function ask(message, { danger = false, okText = 'Đồng ý' } = {}) {
  if (!pushAsk) return Promise.resolve(window.confirm(message))
  return new Promise((resolve) => pushAsk({ message, danger, okText, resolve }))
}

/** Gan 1 lan trong App: noi hien toast + hop xac nhan. */
export function UiHost() {
  const [toasts, setToasts] = useState([])
  const [dialog, setDialog] = useState(null)
  const okRef = useRef(null)

  useEffect(() => {
    let seq = 0
    pushToast = (t) => {
      const id = ++seq
      setToasts((list) => [...list.slice(-3), { ...t, id }])
      setTimeout(() => setToasts((list) => list.filter((x) => x.id !== id)), t.type === 'error' ? 6000 : 3000)
    }
    pushAsk = setDialog
    return () => { pushToast = null; pushAsk = null }
  }, [])

  useEffect(() => { if (dialog) okRef.current?.focus() }, [dialog])

  const close = (answer) => { dialog.resolve(answer); setDialog(null) }

  return (
    <>
      <div className="toasts" role="status" aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} className={`toast toast-${t.type}`}
            onClick={() => setToasts((list) => list.filter((x) => x.id !== t.id))}>
            <span className="toast-icon">{t.type === 'error' ? '!' : '✓'}</span>
            <span style={{ whiteSpace: 'pre-line' }}>{t.msg}</span>
          </div>
        ))}
      </div>
      {dialog && (
        <div className="modal-bg" onMouseDown={(e) => e.target === e.currentTarget && close(false)}
          onKeyDown={(e) => e.key === 'Escape' && close(false)}>
          <div className="card modal confirm" role="alertdialog" aria-modal="true">
            <p style={{ whiteSpace: 'pre-line' }}>{dialog.message}</p>
            <div className="row end">
              <button className="btn ghost" onClick={() => close(false)}>Hủy</button>
              <button ref={okRef} className={dialog.danger ? 'btn danger-solid' : 'btn primary'} onClick={() => close(true)}>
                {dialog.okText}
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  )
}

/** Menu "⋯": items = [{ label, onClick, tone: 'danger'|'warn'|'ok', hidden, disabled, title }] */
export function Menu({ items, label = 'Thêm thao tác' }) {
  // pos != null = dang mo. Menu dat position: fixed theo vi tri nut -> khong bi bang (overflow) cat mat
  const [pos, setPos] = useState(null)
  const btn = useRef(null)
  const list = useRef(null)
  const close = () => setPos(null)
  useEffect(() => {
    if (!pos) return
    const off = (e) => { if (!list.current?.contains(e.target) && !btn.current?.contains(e.target)) close() }
    const esc = (e) => e.key === 'Escape' && close()
    document.addEventListener('mousedown', off)
    document.addEventListener('keydown', esc)
    window.addEventListener('scroll', close, true)
    window.addEventListener('resize', close)
    return () => {
      document.removeEventListener('mousedown', off)
      document.removeEventListener('keydown', esc)
      window.removeEventListener('scroll', close, true)
      window.removeEventListener('resize', close)
    }
  }, [pos])
  const shown = items.filter((i) => !i.hidden)
  if (!shown.length) return null
  const toggle = () => {
    if (pos) return close()
    const r = btn.current.getBoundingClientRect()
    const height = shown.length * 36 + 10
    const up = r.bottom + height + 8 > window.innerHeight && r.top > height   // het cho phia duoi -> mo len tren
    setPos({ right: window.innerWidth - r.right, ...(up ? { bottom: window.innerHeight - r.top + 4 } : { top: r.bottom + 4 }) })
  }
  return (
    <div className="menu">
      <button ref={btn} className="btn sm icon" aria-label={label} title={label} aria-haspopup="menu" aria-expanded={!!pos}
        onClick={toggle}>⋯</button>
      {pos && (
        <div ref={list} className="menu-list" role="menu" style={{ position: 'fixed', ...pos }}>
          {shown.map((i) => (
            <button key={i.label} role="menuitem" className={`menu-item ${i.tone || ''}`} disabled={i.disabled} title={i.title}
              onClick={() => { close(); i.onClick() }}>{i.label}</button>
          ))}
        </div>
      )}
    </div>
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
