const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '/api/v1').replace(/\/$/, '')

export class ApiError extends Error {
  constructor(message, status, requestId, code) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.requestId = requestId
    this.code = code
  }
}

function errorDetails(payload, fallback) {
  if (typeof payload?.detail === 'string') return { message: payload.detail }
  if (payload?.detail && typeof payload.detail === 'object' && !Array.isArray(payload.detail)) {
    return {
      message: payload.detail.message || fallback,
      code: payload.detail.code,
    }
  }
  if (Array.isArray(payload?.detail)) {
    return { message: payload.detail.map((item) => item.msg || 'Invalid value').join(', ') }
  }
  return { message: fallback }
}

async function request(path, { token, body, headers, ...options } = {}) {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    body,
    headers: {
      Accept: 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...headers,
    },
  })

  const contentType = response.headers.get('content-type') || ''
  const payload = response.status !== 204 && contentType.includes('application/json')
    ? await response.json()
    : null
  if (!response.ok) {
    const details = errorDetails(payload, `Request failed with status ${response.status}`)
    throw new ApiError(
      details.message,
      response.status,
      payload?.request_id || response.headers.get('x-request-id'),
      details.code,
    )
  }
  return payload
}

function jsonRequest(path, payload, options = {}) {
  return request(path, {
    ...options,
    body: JSON.stringify(payload),
    headers: { 'Content-Type': 'application/json', ...options.headers },
  })
}

export const api = {
  register: (credentials) => jsonRequest('/auth/register', credentials, { method: 'POST' }),
  login: (credentials) => jsonRequest('/auth/login', credentials, { method: 'POST' }),
  verifyEmail: (token) => jsonRequest('/auth/verify-email', { token }, { method: 'POST' }),
  resendVerification: (payload) =>
    jsonRequest('/auth/resend-verification', payload, { method: 'POST' }),
  me: (token) => request('/auth/me', { token }),
  listFiles: (token, status = '') =>
    request(`/files?limit=100${status ? `&status=${encodeURIComponent(status)}` : ''}`, { token }),
  upload: (token, file, targetFormat) => {
    const form = new FormData()
    form.append('file', file)
    form.append('target_format', targetFormat)
    return request('/files', { method: 'POST', token, body: form })
  },
  getFile: (token, id) => request(`/files/${id}`, { token }),
  retryFile: (token, id) => request(`/files/${id}/retry`, { method: 'POST', token }),
  deleteFile: (token, id) => request(`/files/${id}`, { method: 'DELETE', token }),
  getDownload: (token, id, variant) =>
    request(`/files/${id}/download?variant=${encodeURIComponent(variant)}`, { token }),
  listNotifications: (token, unreadOnly = false) =>
    request(`/notifications?limit=100&unread_only=${unreadOnly}`, { token }),
  markNotificationRead: (token, id) =>
    request(`/notifications/${id}/read`, { method: 'POST', token }),
}
