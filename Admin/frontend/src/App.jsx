import { useEffect, useState } from 'react'
import { api, getToken, setToken, setUnauthorizedHandler } from './api.js'
import { cacheClear, cacheGet, cacheSet } from './hooks.js'
import Login from './pages/Login.jsx'
import Licenses from './pages/Licenses.jsx'
import Customers from './pages/Customers.jsx'
import Logs from './pages/Logs.jsx'
import Admins from './pages/Admins.jsx'
import ChangePassword from './pages/ChangePassword.jsx'
import ForgotPassword from './pages/ForgotPassword.jsx'
import ResetPassword from './pages/ResetPassword.jsx'
import { Icon, UiHost, useTheme } from './ui.jsx'

// Link trong email: <FRONTEND_URL>/#reset-password=<token>. Doc 1 lan roi xoa khoi thanh dia chi/lich su.
function takeResetToken() {
  const m = window.location.hash.match(/^#reset-password=([A-Za-z0-9_-]+)$/)
  if (m) window.history.replaceState(null, '', window.location.pathname + window.location.search)
  return m ? m[1] : null
}

// Doc 1 lan luc tai trang (StrictMode goi initializer cua useState 2 lan)
const INITIAL_RESET_TOKEN = takeResetToken()

export default function App() {
  // F5: hien ngay giao dien bang thong tin admin lan truoc (sessionStorage), /api/auth/me kiem tra lai phia sau;
  // token het han / bi thu hoi thi tu dang xuat nhu cu
  const [me, setMeState] = useState(() => (getToken() ? cacheGet('me') ?? null : null))
  const setMe = (m) => { if (m) cacheSet('me', m); setMeState(m) }
  const [loading, setLoading] = useState(() => !!getToken() && !cacheGet('me'))
  const [tab, setTabState] = useState('licenses')
  // Tab da mo thi giu lai (chi an di) -> chuyen qua lai khong phai tai lai tu dau
  const [visited, setVisited] = useState({ licenses: true })
  const setTab = (t) => { setVisited((v) => (v[t] ? v : { ...v, [t]: true })); setTabState(t) }
  const [userFilter, setUserFilter] = useState(null) // xem key cua 1 khach (tu trang Khach hang)
  const [resetToken, setResetToken] = useState(INITIAL_RESET_TOKEN)
  const [authView, setAuthView] = useState('login') // login | forgot
  const [notice, setNotice] = useState('')
  const [menuOpen, setMenuOpen] = useState(false)   // menu trai tren dien thoai
  const [theme, toggleTheme] = useTheme()

  // Dien thoai: Esc dong menu trai
  useEffect(() => {
    if (!menuOpen) return
    const onKey = (e) => e.key === 'Escape' && setMenuOpen(false)
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [menuOpen])

  const logout = () => {
    cacheClear()   // khong de du lieu khach hang cua phien nay lai cho nguoi dang nhap sau
    setToken(null)
    setMe(null)
    setTabState('licenses')
    setVisited({ licenses: true })
  }

  useEffect(() => {
    // Mo link dat lai mat khau khi trang admin dang mo san (chi doi #hash, khong tai lai trang)
    const onHash = () => { const t = takeResetToken(); if (t) setResetToken(t) }
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])

  // Dang nhap xong: sau khi tab Quan ly Key tai xong (~1s) thi tai ngam san cac tab con lai -> bam sang la co ngay
  useEffect(() => {
    if (!me) return
    const t = setTimeout(() => setVisited((v) => ({ ...v, customers: true, logs: true, admins: true })), 1000)
    return () => clearTimeout(t)
  }, [me?.id])

  useEffect(() => {
    setUnauthorizedHandler(logout)
    if (!getToken()) return
    api.get('/api/auth/me').then(setMe).catch(logout).finally(() => setLoading(false))
  }, [])

  if (resetToken) {
    return (
      <ResetPassword token={resetToken}
        onDone={(message) => { setResetToken(null); setNotice(message); setAuthView('login'); logout() }}
        onRequestNew={() => { setResetToken(null); setAuthView('forgot') }} />
    )
  }
  if (loading) return <div className="center muted">Đang tải...</div>
  if (!me) {
    if (authView === 'forgot') return <ForgotPassword onBack={() => setAuthView('login')} />
    return (
      <Login notice={notice} onForgot={() => { setNotice(''); setAuthView('forgot') }}
        onLogin={(token, admin) => { setToken(token); setMe(admin); setNotice('') }} />
    )
  }

  const tabs = [
    ['licenses', 'Quản lý Key'],
    ['customers', 'Khách hàng'],
    ['logs', 'Lịch sử'],
    ...(me.is_superadmin ? [['admins', 'Quản lý Admin']] : []),
    ['password', 'Đổi mật khẩu'],
  ]

  const current = tabs.find(([id]) => id === tab)?.[1]

  return (
    <div className="layout">
      <UiHost />
      {/* Dien thoai: thanh tren cung + nut mo menu */}
      <header className="topbar">
        <button type="button" className="btn ghost icon" aria-label="Mở menu" aria-expanded={menuOpen} aria-controls="sidebar"
          onClick={() => setMenuOpen(true)}><Icon name="menu" /></button>
        <b>{current}</b>
        <button type="button" className="btn ghost icon" aria-label={theme === 'dark' ? 'Chuyển sang giao diện sáng' : 'Chuyển sang giao diện tối'}
          onClick={toggleTheme}><Icon name={theme === 'dark' ? 'sun' : 'moon'} /></button>
      </header>
      {menuOpen && <div className="scrim" onClick={() => setMenuOpen(false)} />}
      {/* Tren dien thoai, menu dong = an khoi ban phim / trinh doc man hinh (visibility: hidden trong CSS) */}
      <aside id="sidebar" className={menuOpen ? 'sidebar open' : 'sidebar'}>
        <div className="brand"><Icon name="key" size={20} /> License Admin</div>
        <nav aria-label="Điều hướng chính">
          {tabs.map(([id, label]) => (
            <button key={id} type="button" className={tab === id ? 'nav active' : 'nav'} aria-current={tab === id ? 'page' : undefined}
              onClick={() => { setTab(id); setMenuOpen(false) }}>{label}</button>
          ))}
        </nav>
        <div className="me">
          <div><b>{me.username}</b></div>
          <div className="muted small">{me.is_superadmin ? 'Super Admin' : 'Admin'}</div>
          <button type="button" className="btn ghost full theme-btn" onClick={toggleTheme}>
            <Icon name={theme === 'dark' ? 'sun' : 'moon'} size={16} /> {theme === 'dark' ? 'Giao diện sáng' : 'Giao diện tối'}</button>
          <button type="button" className="btn ghost full" onClick={logout}>Đăng xuất</button>
        </div>
      </aside>
      <main className="content">
        {visited.licenses && (
          <div hidden={tab !== 'licenses'}>
            <Licenses me={me} active={tab === 'licenses'} userFilter={userFilter} clearUserFilter={() => setUserFilter(null)} />
          </div>
        )}
        {visited.customers && (
          <div hidden={tab !== 'customers'}>
            <Customers active={tab === 'customers'} onShowKeys={(u) => { setUserFilter(u); setTab('licenses') }} />
          </div>
        )}
        {visited.logs && <div hidden={tab !== 'logs'}><Logs active={tab === 'logs'} /></div>}
        {visited.admins && me.is_superadmin && <div hidden={tab !== 'admins'}><Admins me={me} active={tab === 'admins'} /></div>}
        {tab === 'password' && <ChangePassword me={me} onUpdated={setMe} />}
      </main>
    </div>
  )
}
