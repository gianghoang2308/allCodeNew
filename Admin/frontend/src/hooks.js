import { useEffect, useRef } from 'react'

// Tab duoc giu tren man hinh (an di khi chuyen tab) -> quay lai thi hien ngay du lieu cu,
// dong thoi tai lai ngam de cap nhat (lan mount dau da co useEffect tai rieng nen bo qua).
export function useRefreshOnShow(active, load) {
  const first = useRef(true)
  useEffect(() => {
    if (first.current) { first.current = false; return }
    if (active) load()
  }, [active])
}
