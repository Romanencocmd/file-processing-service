export function formatBytes(bytes = 0) {
  if (bytes < 1024) return `${bytes} B`
  const units = ['KB', 'MB', 'GB']
  let value = bytes / 1024
  let unit = units[0]
  for (let index = 1; value >= 1024 && index < units.length; index += 1) {
    value /= 1024
    unit = units[index]
  }
  return `${value >= 10 ? value.toFixed(0) : value.toFixed(1)} ${unit}`
}

export function formatDate(value, includeTime = true) {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
    year: date.getFullYear() !== new Date().getFullYear() ? 'numeric' : undefined,
    ...(includeTime ? { hour: 'numeric', minute: '2-digit' } : {}),
  }).format(date)
}

export function relativeTime(value) {
  if (!value) return 'just now'
  const seconds = Math.round((new Date(value).getTime() - Date.now()) / 1000)
  const ranges = [
    ['year', 31_536_000],
    ['month', 2_592_000],
    ['week', 604_800],
    ['day', 86_400],
    ['hour', 3_600],
    ['minute', 60],
  ]
  const formatter = new Intl.RelativeTimeFormat('en-US', { numeric: 'auto' })
  for (const [unit, size] of ranges) {
    if (Math.abs(seconds) >= size) return formatter.format(Math.round(seconds / size), unit)
  }
  return 'just now'
}

export function displayName(email = '') {
  const prefix = email.split('@')[0] || 'Workspace'
  return prefix
    .split(/[._-]+/)
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(' ')
}

export function statusLabel(status = '') {
  return status.charAt(0).toUpperCase() + status.slice(1)
}

export function withoutTrailingDots(value = '') {
  return String(value).replace(/[.…]+$/u, '')
}

export function convertedFormat(file) {
  if (file.target_format && file.target_format !== 'auto') return file.target_format
  const resultExtension = file.result_name?.split('.').pop()
  if (resultExtension) return resultExtension === 'jpg' ? 'jpeg' : resultExtension
  return {
    image: 'webp',
    pdf: 'pdf',
    csv: 'csv',
    json: 'json',
    spreadsheet: 'xlsx',
    text: 'txt',
    document: 'txt',
  }[file.processing_kind] || 'file'
}
