import axios from 'axios'

const api = axios.create({ baseURL: '/api/v1', timeout: 30000 })

api.interceptors.request.use((cfg) => {
  const raw = localStorage.getItem('fx_auth')
  if (raw) {
    try {
      const t = JSON.parse(raw).token
      if (t) cfg.headers.Authorization = `Bearer ${t}`
    } catch (e) {
      /* ignore */
    }
  }
  return cfg
})

api.interceptors.response.use(
  (r) => r,
  (err) => {
    if (err.response && err.response.status === 401 && !(err.config && err.config.skipAuthRedirect)) {
      localStorage.removeItem('fx_auth')
      if (!location.pathname.startsWith('/login')) location.href = '/login'
    }
    return Promise.reject(err)
  },
)

export function errMsg(e) {
  const d = e && e.response && e.response.data && e.response.data.detail
  if (typeof d === 'string') return d
  if (Array.isArray(d)) return d.map((x) => (x && x.msg) || JSON.stringify(x)).join('；')
  if (d && d.message) return d.message
  return (e && e.message) || '请求失败'
}

export default api
