import type { Citation } from './api'

export function timestamp(seconds: number) {
  const value = Math.floor(Math.max(0, seconds))
  const hours = Math.floor(value / 3600)
  const minutes = Math.floor(value / 60) % 60
  return (hours ? hours + ':' : '') + (hours ? String(minutes).padStart(2, '0') : minutes) + ':' + String(value % 60).padStart(2, '0')
}

export function citationLabel(citation: Citation) {
  return citation.filename + ' · ' + (citation.start_seconds == null ? 'Page ' + citation.page_number
    : timestamp(citation.start_seconds) + (citation.end_seconds == null ? '' : '–' + timestamp(citation.end_seconds)))
}

export function citationHref(citation: Citation) {
  return citation.start_seconds == null
    ? '/app/documents?' + new URLSearchParams({ id: citation.document_id, page: String(citation.page_number) })
    : '/app/videos?' + new URLSearchParams({ id: citation.document_id, t: String(citation.start_seconds) })
}
