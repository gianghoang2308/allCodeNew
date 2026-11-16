import { useEffect, useRef } from 'react'

// Tab duoc giu tren man hinh (an di khi chuyen tab) -> quay lai thi hien ngay du lieu cu,
// dong thoi tai lai ngam de cap nhat (lan mount dau da co useAutoLoad tai rieng nen bo qua).
export function useRefreshOnShow(active, load) {
  const first = useRef(true)
  useEffect(() => {
    if (first.current) { first.current = false; return }
    if (active) load()
  }, [active])
}

// Tai du lieu khi mo trang / doi bo loc. Chi cho 300ms khi dang GO o tim kiem (tranh goi API moi phim);
// lan dau va doi o chon (tool, goi, trang thai...) thi tai ngay, khong cho vo ich.
export function useAutoLoad(load, deps, search = '') {
  const prevSearch = useRef(null)
  useEffect(() => {
    const typing = prevSearch.current !== null && prevSearch.current !== search
    prevSearch.current = search
    if (!typing) { load(); return }
    const t = setTimeout(load, 300)
    return () => clearTimeout(t)
  }, deps)
}
