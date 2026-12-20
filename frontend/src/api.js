const TOKEN_KEY = 'openalfred.session'
export const token = () => sessionStorage.getItem(TOKEN_KEY) || ''
export function setToken(value) {
  if (value) sessionStorage.setItem(TOKEN_KEY, value)
  else sessionStorage.removeItem(TOKEN_KEY)
}

export async function request(path, {method = 'GET', body, signal, auth = true, raw = false} = {}) {
  const headers = new Headers()
  const current = token()
  if (auth && current) headers.set('Authorization', `Bearer ${current}`)
  if (body !== undefined && !(body instanceof FormData)) headers.set('Content-Type', 'application/json')
  const response = await fetch(path, {method, headers, body: body instanceof FormData ? body : body === undefined ? undefined : JSON.stringify(body), signal})
  if (!response.ok) {
    const data = await response.json().catch(() => ({}))
    if (auth && response.status === 401 && current === token()) {
      setToken('')
      window.dispatchEvent(new Event('alfred-unauthorized'))
    }
    const detail = data.detail || data.message || `请求失败 (${response.status})`
    throw new Error(typeof detail === 'string' ? detail : Array.isArray(detail) ? detail.map(item => item.msg).join('；') : JSON.stringify(detail))
  }
  if (raw) return response
  return response.status === 204 ? null : response.json()
}

export function upload(path, file, fields = {}) {
  const form = new FormData()
  form.append('file', file)
  for (const [key, value] of Object.entries(fields)) form.append(key, value)
  return request(path, {method: 'POST', body: form})
}

export const id = value => encodeURIComponent(value)
export function localInput(value) {
  const date = new Date(value)
  if (!value || Number.isNaN(date.getTime())) return ''
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16)
}
export const displayDate = value => value ? new Date(value).toLocaleString('zh-CN', {year:'numeric', month:'2-digit', day:'2-digit', hour:'2-digit', minute:'2-digit'}) : '未设置'

export async function* readSSE(body) {
  if (!body) throw new Error('服务器没有返回流式响应')
  const reader = body.getReader(), decoder = new TextDecoder()
  let pending = ''
  try {
    while (true) {
      const {value, done} = await reader.read()
      pending += done ? decoder.decode() : decoder.decode(value, {stream:true})
      // CRLF can be split between network chunks. Match complete frames only.
      let separator
      while ((separator = /\r?\n\r?\n/.exec(pending))) {
        const frame = pending.slice(0, separator.index)
        pending = pending.slice(separator.index + separator[0].length)
        const event = frame.split(/\r?\n/).find(line => line.startsWith('event:'))?.slice(6).trim() || 'message'
        const data = frame.split(/\r?\n/).filter(line => line.startsWith('data:')).map(line => line.slice(5).replace(/^ /, '')).join('\n')
        if (data) { try { yield {event, data:JSON.parse(data)} } catch { yield {event, data} } }
      }
      if (done) break
    }
  } finally { reader.releaseLock() }
}

export function plainText(content) {
  if (typeof content === 'string') return content
  return Array.isArray(content) ? content.map(item => typeof item === 'string' ? item : item?.text || item?.refusal || '').join('') : ''
}
