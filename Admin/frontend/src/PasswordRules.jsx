// Chinh sach mat khau - khop voi security.password_problem o backend
const bytes = (s) => new TextEncoder().encode(s).length

export function passwordChecks(pw, username) {
  return [
    ['8–72 ký tự', pw.length >= 8 && bytes(pw) <= 72],
    ['Có chữ cái', /\p{L}/u.test(pw)],
    ['Có chữ số', /\d/.test(pw)],
    ...(username ? [['Không chứa tên đăng nhập', !pw.toLowerCase().includes(username.toLowerCase())]] : []),
  ]
}

export const passwordValid = (pw, username) =>
  passwordChecks(pw, username).every(([, ok]) => ok) && pw.trim() === pw

export default function PasswordRules({ password, username }) {
  return (
    <ul className="pw-rules">
      {passwordChecks(password, username).map(([label, ok]) => (
        <li key={label} className={ok ? 'ok' : ''}>{ok ? '✓' : '○'} {label}</li>
      ))}
    </ul>
  )
}
