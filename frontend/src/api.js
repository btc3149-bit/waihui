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
  const resp = e && e.response
  const d = resp && resp.data && resp.data.detail
  if (typeof d === 'string' && d) return d
  if (Array.isArray(d)) return d.map((x) => (x && x.msg) || JSON.stringify(x)).join('；')
  if (d && d.message) return d.message
  if (!resp) {
    // 断网 / 后端未响应 / 超时：axios 默认是英文报错，转成中文提示
    const msg = String((e && e.message) || '')
    if (/timeout/i.test(msg) || (e && e.code === 'ECONNABORTED')) return '请求超时，请稍后重试'
    return '网络异常，请检查网络连接后重试'
  }
  if (resp.status >= 500) return `服务暂时不可用（HTTP ${resp.status}），请稍后重试`
  if (resp.status === 403) return '没有权限或账号已被停用'
  if (resp.status === 429) return '操作过于频繁，请稍后再试'
  return (e && e.message) || '请求失败'
}

export default api
