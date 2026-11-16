import { useEffect, useState } from 'react'
import { api, EVENT_LABEL, PRODUCTS } from '../api.js'
import { LogTable } from './Licenses.jsx'
import { cacheGet, cacheSet, useAutoLoad, useRefreshOnShow } from '../hooks.js'

export default function Logs({ active = true }) {
  const [logs, setLogs] = useState(() => cacheGet('logs') ?? null)
  const [filters, setFilters] = useState({ search: '', product: '', event: '', success: '' })
  const [error, setError] = useState('')

  const load = async () => {
    try {
      const qs = new URLSearchParams(Object.entries(filters).filter(([, v]) => v)).toString()
      const data = await api.get(`/api/logs?${qs}`)
      if (!qs) cacheSet('logs', data)   // chi luu danh sach khong loc
      setLogs(data)
      setError('')
    } catch (err) {
      setError(err.message)
    }
  }

  useAutoLoad(load, [filters], filters.search)
  useRefreshOnShow(active, load)

  return (
    <>
      <div className="header">
        <h1>Lịch sử kích hoạt &amp; đăng nhập</h1>
        <button className="btn ghost" onClick={load}>↻ Tải lại</button>
      </div>
      <div className="filters">
        <input placeholder="Tìm key, mã máy, nội dung..." value={filters.search}
          onChange={(e) => setFilters({ ...filters, search: e.target.value })} />
        <select value={filters.product} onChange={(e) => setFilters({ ...filters, product: e.target.value })}>
          <option value="">Tất cả sản phẩm</option>
          {PRODUCTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
        <select value={filters.event} onChange={(e) => setFilters({ ...filters, event: e.target.value })}>
          <option value="">Tất cả sự kiện</option>
          {Object.entries(EVENT_LABEL).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
        <select value={filters.success} onChange={(e) => setFilters({ ...filters, success: e.target.value })}>
          <option value="">Thành công &amp; thất bại</option>
          <option value="true">Thành công</option>
          <option value="false">Thất bại</option>
        </select>
      </div>
      {error && <div className="error">{error}</div>}
      <div className="card table-wrap">
        {logs ? <LogTable logs={logs} showKey /> : <div className="muted center-text">Đang tải...</div>}
      </div>
      <div className="muted small">Hiển thị 300 sự kiện gần nhất.</div>
    </>
  )
}
