import { Icon, useTheme } from './ui.jsx'

// Khung chung cho man hinh dang nhap / quen mat khau / dat lai mat khau:
// nen toi gian kieu Apple, the kinh o giua, logo, nut doi giao dien sang/toi o goc.
export default function AuthLayout({ title, subtitle, children }) {
  const [theme, toggleTheme] = useTheme()
  return (
    <div className="auth">
      {/* Nen toi gian: mau trung tinh + mot quang sang diu (an voi trinh doc man hinh) */}
      <div className="auth-bg" aria-hidden="true">
        <div className="auth-glow g1" />
        <div className="auth-glow g2" />
      </div>
      <button type="button" className="auth-theme" onClick={toggleTheme}
        aria-label={theme === 'dark' ? 'Chuyển sang giao diện sáng' : 'Chuyển sang giao diện tối'}
        title={theme === 'dark' ? 'Giao diện sáng' : 'Giao diện tối'}>
        <Icon name={theme === 'dark' ? 'sun' : 'moon'} size={18} />
      </button>
      <main className="auth-card">
        <div className="auth-mark"><Icon name="key" size={26} /></div>
        <h1 className="auth-title">{title}</h1>
        {subtitle && <p className="auth-sub">{subtitle}</p>}
        <div className="auth-body">{children}</div>
      </main>
      <p className="auth-foot">License Admin · Khu vực dành riêng cho quản trị viên</p>
    </div>
  )
}
