import { Icon, useTheme } from './ui.jsx'

// Khung chung cho man hinh dang nhap / quen mat khau / dat lai mat khau:
// nen co quang sang, the kinh o giua, logo, nut doi giao dien sang/toi o goc.
export default function AuthLayout({ title, subtitle, children }) {
  const [theme, toggleTheme] = useTheme()
  return (
    <div className="auth">
      {/* Nen trang tri: luoi mo, chum sang, quang mau, vong kinh va the kinh noi (an voi trinh doc man hinh) */}
      <div className="auth-bg" aria-hidden="true">
        <div className="auth-orb o1" />
        <div className="auth-orb o2" />
        <div className="auth-orb o3" />
        <div className="auth-beam" />
        <div className="auth-grid" />
        <div className="auth-ring r1" />
        <div className="auth-ring r2" />
        <div className="auth-float f1">
          <span className="af-ico"><Icon name="key" size={16} /></span>
          <span className="af-text"><b>SKT-••••-••••-ZL04</b><small><i className="af-dot" />Hoạt động</small></span>
        </div>
        <div className="auth-float f2">
          <span className="af-chip zalo">Zalo</span><span className="af-chip email">Email</span><span className="af-chip sms">SMS</span>
        </div>
        <div className="auth-float f3"><Icon name="lock" size={20} /></div>
        <div className="auth-float f4"><Icon name="check" size={18} /></div>
      </div>
      <button type="button" className="auth-theme" onClick={toggleTheme}
        aria-label={theme === 'dark' ? 'Chuyển sang giao diện sáng' : 'Chuyển sang giao diện tối'}
        title={theme === 'dark' ? 'Giao diện sáng' : 'Giao diện tối'}>
        <Icon name={theme === 'dark' ? 'sun' : 'moon'} size={18} />
      </button>
      <main className="auth-card">
        <div className="auth-mark"><Icon name="key" size={26} /></div>
        <div className="auth-eyebrow">License Admin</div>
        <h1 className="auth-title">{title}</h1>
        {subtitle && <p className="auth-sub">{subtitle}</p>}
        <div className="auth-body">{children}</div>
      </main>
      <p className="auth-foot">Khu vực dành riêng cho quản trị viên</p>
    </div>
  )
}
