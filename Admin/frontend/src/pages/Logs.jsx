import { useState } from 'react'
import { api, EVENT_LABEL, PRODUCTS } from '../api.js'
import { LogTable } from './Licenses.jsx'
import { cacheGet, cacheSet, useAutoLoad, useRefreshOnShow } from '../hooks.js'
import { Icon, RefreshError, ResultCount, StatusBlock } from '../ui.jsx'

const LIMIT = 300   // backend /api/logs tra toi da 300 su kien gan nhat (mac dinh)
const NO_FILTERS = { search: '', product: '', event: '', success: '' }

export default function Logs({ active = true }) {
  const [logs, setLogs] = useState(() => cacheGet('logs') ?? null)
  const [filters, setFilters] = useState(NO_FILTERS)
  const [error, setError] = useState('')

  const load = async () => {
    setError('')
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
  const filtered = Object.values(filters).some(Boolean)

  return (
    <>
      <div className="header">
        <h1>Lịch sử kích hoạt &amp; đăng nhập</h1>
        <button className="btn ghost" onClick={load}><Icon name="refresh" size={16} /> Tải lại</button>
      </div>
      <div className="filters">
        <input placeholder="Tìm key, mã máy, nội dung..." aria-label="Tìm trong lịch sử" value={filters.search}
          onChange={(e) => setFilters({ ...filters, search: e.target.value })} />
        <select aria-label="Lọc theo sản phẩm" value={filters.product} onChange={(e) => setFilters({ ...filters, product: e.target.value })}>
          <option value="">Tất cả sản phẩm</option>
          {PRODUCTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
        <select aria-label="Lọc theo sự kiện" value={filters.event} onChange={(e) => setFilters({ ...filters, event: e.target.value })}>
          <option value="">Tất cả sự kiện</option>
          {Object.entries(EVENT_LABEL).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
        <select aria-label="Lọc theo kết quả" value={filters.success} onChange={(e) => setFilters({ ...filters, success: e.target.value })}>
          <option value="">Thành công &amp; thất bại</option>
          <option value="true">Thành công</option>
          <option value="false">Thất bại</option>
        </select>
      </div>
      {logs && <RefreshError error={error} onRetry={load} />}
      <ResultCount rows={logs}>
        {logs?.length >= LIMIT
          ? <>Hiện {LIMIT} sự kiện gần nhất — các sự kiện cũ hơn không hiển thị. Thu hẹp bộ lọc hoặc tìm kiếm để xem sự kiện cũ hơn.</>
          : undefined}
      </ResultCount>
      <div className="card table-wrap">
        {logs
          ? <LogTable logs={logs} showKey
              empty={filtered
                ? <><span className="muted">Không có kết quả phù hợp với bộ lọc.</span>{' '}
                  <button type="button" className="btn sm" onClick={() => setFilters(NO_FILTERS)}>Xóa bộ lọc</button></>
                : 'Chưa có lịch sử'} />
          : <div className="center-text">{error ? <StatusBlock error={error} onRetry={load} /> : <span className="muted">Đang tải...</span>}</div>}
      </div>
    </>
  )
}
