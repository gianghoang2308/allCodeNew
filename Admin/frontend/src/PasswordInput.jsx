import { useState } from 'react'

export function EyeIcon({ open }) {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z" />
      <circle cx="12" cy="12" r="3" />
      {!open && <line x1="3" y1="3" x2="21" y2="21" />}
    </svg>
  )
}

export default function PasswordInput(props) {
  const [show, setShow] = useState(false)
  return (
    <div className="pw-wrap">
      <input {...props} type={show ? 'text' : 'password'} autoComplete="off" spellCheck={false} />
      <button type="button" className="pw-toggle" onClick={() => setShow(!show)} title={show ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'}>
        <EyeIcon open={show} />
      </button>
    </div>
  )
}
