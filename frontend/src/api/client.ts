import axios from 'axios'
import type { Session, User } from '../types/auth'

const baseURL = import.meta.env.VITE_API_BASE_URL || '/api'
export function apiUrl(path: string) {
  return new URL(baseURL.replace(/\/$/, '') + path, window.location.origin).href
}

const auth = axios.create({ baseURL, withCredentials: true, timeout: 15_000 })
export const api = axios.create({ baseURL, withCredentials: true, timeout: 15_000 })
let accessToken: string | undefined
let pendingRefresh: Promise<Session> | undefined
let onSessionChanged: (user: User | null) => void = () => {}

export function observeSession(listener: (user: User | null) => void) {
  onSessionChanged = listener
  return () => { onSessionChanged = () => {} }
}

function setSession(session: Session | null) {
  accessToken = session?.access_token
  onSessionChanged(session?.user ?? null)
  return session
}

async function withSessionLock<T>(work: () => Promise<T>): Promise<T> {
  return navigator.locks ? await navigator.locks.request('tutor-auth', work) : work()
}

export function refreshSession() {
  pendingRefresh ??= withSessionLock(async () => {
    const response = await auth.post<Session>('/auth/refresh')
    setSession(response.data)
    return response.data
  }).catch((error: unknown) => {
    if (isUnauthorized(error)) setSession(null)
    throw error
  }).finally(() => { pendingRefresh = undefined })
  return pendingRefresh
}

api.interceptors.request.use((config) => {
  if (accessToken) config.headers.set('Authorization', 'Bearer ' + accessToken)
  return config
})

export async function voiceStatus() {
  return (await withAccess(() => api.get<{ transcription: boolean; speech: boolean }>('/voice/status'))).data
}

export async function voiceSocketInfo() {
  await voiceStatus()
  if (!accessToken) throw new Error('Please sign in again.')
  const url = new URL('/ws/voice', new URL(baseURL, window.location.origin))
  url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:'
  return { url, token: accessToken }
}

export function isUnauthorized(error: unknown) {
  return axios.isAxiosError(error) && error.response?.status === 401
}

export async function withAccess<T>(work: () => Promise<T>): Promise<T> {
  try {
    return await work()
  } catch (error) {
    if (!isUnauthorized(error)) throw error
    await refreshSession()
    return work()
  }
}

export async function signIn(data: { email: string; password: string }) {
  return withSessionLock(async () => setSession((await auth.post<Session>('/auth/login', data)).data))
}

export async function signUp(data: { name: string; email: string; password: string }) {
  return withSessionLock(async () => setSession((await auth.post<Session>('/auth/register', data)).data))
}

export function signOut() {
  return withSessionLock(async () => {
    await auth.post('/auth/logout')
    setSession(null)
  })
}

export function forgotPassword(data: { email: string }) {
  return auth.post('/auth/forgot-password', data)
}

export async function resetPassword(data: { token: string; password: string }) {
  await auth.post('/auth/reset-password', data)
  setSession(null)
}

export async function updateProfile(data: { name: string; language: User['language'] }) {
  const response = await withAccess(() => api.patch<User>('/auth/me', data))
  onSessionChanged(response.data)
}

export function errorMessage(error: unknown) {
  if (axios.isAxiosError(error)) {
    return error.response?.data?.error?.message || 'Could not reach the tutor. Try again in a moment.'
  }
  return 'Something went wrong. Try again.'
}


export async function deleteAccount(password: string) {
  await withAccess(() => api.delete('/auth/me', { data: { password } }))
  setSession(null)
}
