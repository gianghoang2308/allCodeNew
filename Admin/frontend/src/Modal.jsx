import { useEffect } from 'react'

export default function Modal({ title, children, onClose, wide }) {
  // Esc = dong hop
  useEffect(() => {
    const onKey = (e) => e.key === 'Escape' && onClose()
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [onClose])
  return (
    <div className="modal-bg" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className={wide ? 'card modal wide' : 'card modal'} role="dialog" aria-modal="true" aria-label={title}>
        <div className="header"><h2>{title}</h2><button className="btn ghost sm icon" aria-label="Đóng" onClick={onClose}>✕</button></div>
        {children}
      </div>
    </div>
  )
}
