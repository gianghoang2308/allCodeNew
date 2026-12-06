import { useEffect, useRef } from 'react'

// Luu tam du lieu da tai trong sessionStorage (mat khi dong tab trinh duyet, xoa khi dang xuat) -> bam F5 / mo lai
// trang van hien ngay du lieu lan truoc, roi tai lai ngam de cap nhat.
const PREFIX = 'admin_cache:'
export const cacheGet = (key) => {
  try { const v = sessionStorage.getItem(PREFIX + key); return v ? JSON.parse(v) : undefined } catch { return undefined }
}
export const cacheSet = (key, value) => {
  try { sessionStorage.setItem(PREFIX + key, JSON.stringify(value)) } catch { /* day bo nho / bi chan: bo qua */ }
}
export const cacheClear = () => {
  try { Object.keys(sessionStorage).filter((k) => k.startsWith(PREFIX)).forEach((k) => sessionStorage.removeItem(k)) } catch { /* bo qua */ }
}

// Tab duoc giu tren man hinh (an di khi chuyen tab) -> quay lai thi hien ngay du lieu cu,
// dong thoi tai lai ngam de cap nhat. Chi tai khi chuyen tu an -> hien (lan mount dau da co useAutoLoad tai rieng;
// StrictMode chay effect 2 lan cung khong tai thua).
export function useRefreshOnShow(active, load) {
  const prev = useRef(active)
  useEffect(() => {
    if (active && !prev.current) load()
    prev.current = active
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
