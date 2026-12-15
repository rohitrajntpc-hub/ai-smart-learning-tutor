import { api, withAccess } from '../../api/client'

export type ChatSession = { id: string; title: string; updated_at: string; message_count: number }
export type Citation = { document_id: string; filename: string; page_number: number; available: boolean; start_seconds?: number | null; end_seconds?: number | null }
export type Rating = 'helpful' | 'unhelpful'
export type Message = {
  id: string
  position: number
  role: 'user' | 'assistant'
  text: string
  answer_kind: 'grounded' | 'general' | 'insufficient' | 'image' | null
  citations: Citation[]
  follow_ups?: string[]
  rating: Rating | null
  created_at: string
}
export type Conversation = { session: ChatSession; messages: Message[]; has_older: boolean }
export type Source = { id: string; filename: string; index_status: 'queued' | 'indexing' | 'ready' | 'error' | 'unavailable' | 'extracting' | 'failed' }
export type TutorStatus = { tutor_available: boolean; retrieval_available: boolean; vision_available?: boolean; backup_available?: boolean }
export type Preferences = {
  language: 'en' | 'hi'
  difficulty: 'beginner' | 'intermediate' | 'advanced'
  style: 'simple' | 'examples' | 'technical' | 'steps'
  length: 'short' | 'standard' | 'detailed'
  scope: 'library' | 'selected' | 'general'
  source_strategy?: 'search' | 'overview' | 'text'
}
const sessionsPath = '/chat/sessions'
const sessionPath = (id: string) => sessionsPath + '/' + encodeURIComponent(id)

export async function tutorStatus() {
  return (await withAccess(() => api.get<TutorStatus>('/chat/status'))).data
}

export async function listSources(page: number, search: string) {
  return (await withAccess(() => api.get<{ items: Source[]; has_more: boolean }>('/chat/sources', { params: { page, search } }))).data
}

export async function retryIndex(id: string) {
  await withAccess(() => api.post('/chat/sources/' + encodeURIComponent(id) + '/retry'))
}

export async function listChats(page: number) {
  return (await withAccess(() => api.get<{ items: ChatSession[]; has_more: boolean }>(sessionsPath, { params: { page } }))).data
}

export async function openChat() {
  return (await withAccess(() => api.post<ChatSession>(sessionsPath, {}))).data
}

export async function getConversation(id: string, before?: number) {
  return (await withAccess(() => api.get<Conversation>(sessionPath(id), { params: { before } }))).data
}

export async function sendQuestion(id: string, text: string, preferences: Preferences, documentIds: string[]) {
  return (await withAccess(() => api.post<{ session: ChatSession; messages: Message[] }>(sessionPath(id) + '/messages', {
    text, ...preferences, document_ids: preferences.scope === 'selected' ? documentIds : [],
  }, { timeout: 330_000 }))).data
}

export async function renameChat(id: string, title: string) {
  return (await withAccess(() => api.patch<ChatSession>(sessionPath(id), { title }))).data
}

export async function deleteChat(id: string) {
  await withAccess(() => api.delete(sessionPath(id)))
}

export async function rateAnswer(id: string, messageId: string, rating: Rating | null) {
  await withAccess(() => api.patch(sessionPath(id) + '/messages/' + encodeURIComponent(messageId) + '/feedback', { rating }))
}

export async function loadSource(id: string) {
  return (await withAccess(() => api.get<Source>('/chat/sources/' + encodeURIComponent(id)))).data
}

export async function sendImage(id: string, text: string, preferences: Preferences, file: File) {
  const data = new FormData()
  data.append('file', file)
  data.append('question', JSON.stringify({ text, ...preferences, scope: 'general', document_ids: [] }))
  return (await withAccess(() => api.post<{ session: ChatSession; messages: Message[] }>(sessionPath(id) + '/messages', data,
    { timeout: 330_000 }))).data
}

export async function reportAnswer(id: string, messageId: string, reason: string) {
  await withAccess(() => api.post(sessionPath(id) + '/messages/' + encodeURIComponent(messageId) + '/report', { reason }))
}
