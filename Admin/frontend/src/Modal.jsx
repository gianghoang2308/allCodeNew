import { useEffect, useId, useRef } from 'react'
import { useFocusTrap } from './ui.jsx'

export default function Modal({ title, children, onClose, wide }) {
  const box = useRef(null)
  const titleId = useId()
  // Giu focus trong hop: focus vao o nhap dau tien khi mo, tra focus ve nut da bam khi dong
  useFocusTrap(box)
  // Esc = dong hop (hop xac nhan dang mo phia tren se chan Esc truoc)
  const closeRef = useRef(onClose)
  closeRef.current = onClose
  useEffect(() => {
    const onKey = (e) => e.key === 'Escape' && closeRef.current()
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [])
  return (
    <div className="modal-bg" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div ref={box} tabIndex={-1} className={wide ? 'card modal wide' : 'card modal'} role="dialog" aria-modal="true" aria-labelledby={titleId}>
        <div className="header">
          <h2 id={titleId}>{title}</h2>
          <button type="button" className="btn ghost sm icon" aria-label="Đóng" title="Đóng" onClick={onClose}>✕</button>
        </div>
        {children}
      </div>
    </div>
  )
}
