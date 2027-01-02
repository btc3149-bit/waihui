// 漏斗埋点（P2-1）：fire-and-forget，失败静默，绝不阻塞页面。
// 事件口径见 backend/app/engine/funnel.py；去重在服务端（同会话同事件同信号当日幂等）。
// super_admin 的上报后端直接跳过，前端无需判断角色。

const SID_KEY = 'fx_track_sid'

function sessionId() {
  let v = ''
  try {
    v = sessionStorage.getItem(SID_KEY) || ''
    if (!v) {
      v = (crypto.randomUUID && crypto.randomUUID()) || `sid-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`
      sessionStorage.setItem(SID_KEY, v)
    }
  } catch (e) {
    v = `sid-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`
  }
  return v
}

/**
 * 上报事件（≤50 条）。
 * @param {Array<{signal_id:number|string, event_type:'square_view'|'detail_view'|'follow_click'|'cooperation_contact'}>} items
 */
export function trackEvents(items) {
  if (!items || !items.length) return
  try {
    const raw = localStorage.getItem('fx_auth')
    const token = raw ? (JSON.parse(raw).token || '') : ''
    if (!token) return
    fetch('/api/v1/catalog/signals/events', {
      method: 'POST',
      keepalive: true,
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
      body: JSON.stringify({ session_id: sessionId(), items: items.slice(0, 50) }),
    }).catch(() => {})
  } catch (e) {
    /* 埋点失败静默 */
  }
}
