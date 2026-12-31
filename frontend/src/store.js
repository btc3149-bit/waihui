import { reactive } from 'vue'
import api from './api'

const saved = (() => {
  try {
    return JSON.parse(localStorage.getItem('fx_auth') || 'null')
  } catch (e) {
    return null
  }
})()

export const auth = reactive(
  saved || { token: '', role: '', displayName: '', tenantId: null, userId: null },
)

export function setAuth(data) {
  Object.assign(auth, data)
  localStorage.setItem('fx_auth', JSON.stringify(auth))
}

export function clearAuth() {
  Object.assign(auth, { token: '', role: '', displayName: '', tenantId: null, userId: null })
  localStorage.removeItem('fx_auth')
}

export async function doLogin(username, password) {
  const { data } = await api.post('/auth/login', { username, password })
  setAuth({
    token: data.access_token,
    role: data.role,
    displayName: data.display_name,
    tenantId: data.tenant_id,
    userId: data.user_id,
  })
  return data
}

const ROLE_HOME = { super_admin: '/admin/tenants', tenant_leader: '/tenant/overview', promoter: '/member/ledger' }

export function homeFor(role) {
  // 未知角色返回登录页，避免路由守卫在 '/' 与受限页之间来回重定向
  return ROLE_HOME[role] || '/login'
}

export function currentPeriod() {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`
}

// 金额展示：后端金额是 Decimal 字符串（NUMERIC(20,8)），按字符串加千分位并去掉尾随 0，
// 避免经过 Number 转换导致大额尾数精度丢失
export function fmt(v) {
  if (v === null || v === undefined || v === '') return '—'
  const s = String(v).trim()
  if (/^-?\d+(\.\d+)?$/.test(s)) {
    const neg = s.startsWith('-')
    const body = neg ? s.slice(1) : s
    const [intRaw, decRaw = ''] = body.split('.')
    const intPart = intRaw.replace(/^0+(?=\d)/, '').replace(/\B(?=(\d{3})+(?!\d))/g, ',') || '0'
    const decPart = decRaw.replace(/0+$/, '')
    return (neg ? '-' : '') + intPart + (decPart ? '.' + decPart : '')
  }
  const n = Number(v)
  if (!Number.isFinite(n)) return s
  return n.toLocaleString('zh-CN', { maximumFractionDigits: 8 })
}

// 时间展示：后端返回 UTC ISO 字符串（如 2026-12-30T08:26:00+00:00），转成浏览器本地时间
export function fmtTime(v) {
  if (!v) return '—'
  const d = new Date(v)
  if (Number.isNaN(d.getTime())) return String(v)
  const p = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`
}

export function planLabel(p) {
  return { free: '免费版', pro: '专业版', enterprise: '企业版' }[p] || p || '—'
}
