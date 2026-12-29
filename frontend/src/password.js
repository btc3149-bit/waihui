export function passwordError(pw) {
  const v = pw || ''
  if (v.length < 8) return '密码长度至少 8 位'
  if (!/[A-Za-z]/.test(v) || !/\d/.test(v)) return '密码必须同时包含字母与数字'
  return ''
}
