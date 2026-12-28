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

export function homeFor(role) {
  if (role === 'super_admin') return '/admin/tenants'
  if (role === 'tenant_leader') return '/tenant/overview'
  return '/member/ledger'
}

export function currentPeriod() {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`
}

export function fmt(v) {
  if (v === null || v === undefined || v === '') return '—'
  const n = Number(v)
  if (!Number.isFinite(n)) return String(v)
  return n.toLocaleString('zh-CN', { maximumFractionDigits: 6 })
}
