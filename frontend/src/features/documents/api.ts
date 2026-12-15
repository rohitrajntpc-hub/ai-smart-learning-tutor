import type { AxiosProgressEvent } from 'axios'
import { api, withAccess } from '../../api/client'

export type Status = 'queued' | 'processing' | 'ready' | 'failed'

export type StudyDocument = {
  id: string
  filename: string
  status: Status
  size_bytes: number
  page_count: number | null
  ocr_pages?: number | null
  pages_without_text?: number | null
  pages_to_review?: number[] | null
  error_message: string | null
  created_at: string
}

export type DocumentList = { items: StudyDocument[]; page: number; has_more: boolean; max_bytes: number }
export type PagePreview = { page_number: number; text: string; truncated: boolean }

export const isProcessing = (document: StudyDocument) => document.status === 'queued' || document.status === 'processing'

export async function listDocuments(page: number, search: string) {
  return (await withAccess(() => api.get<DocumentList>('/documents', { params: { page, search } }))).data
}

export async function getDocument(id: string) {
  return (await withAccess(() => api.get<StudyDocument>('/documents/' + encodeURIComponent(id)))).data
}

export async function uploadDocument(file: File, onUploadProgress: (event: AxiosProgressEvent) => void) {
  const data = new FormData()
  data.append('file', file)
  const response = await withAccess(() => api.post<StudyDocument>('/documents/upload', data, {
    timeout: 120_000, onUploadProgress,
  }))
  return response.data
}

export async function getPage(id: string, page: number) {
  const response = await withAccess(() => api.get<PagePreview>('/documents/' + encodeURIComponent(id) + '/pages/' + page))
  return response.data
}

export async function deleteDocument(id: string) {
  await withAccess(() => api.delete('/documents/' + encodeURIComponent(id)))
}

export async function downloadDocument(document: StudyDocument) {
  const response = await withAccess(() => api.get<Blob>('/documents/' + encodeURIComponent(document.id) + '/file', {
    responseType: 'blob',
  }))
  const url = URL.createObjectURL(response.data)
  const link = window.document.createElement('a')
  link.href = url
  link.download = document.filename
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 10_000)
}
