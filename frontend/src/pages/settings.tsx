import { useEffect, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useLocation } from 'react-router-dom'
import { deleteAccount, errorMessage, updateProfile, voiceStatus } from '../api/client'
import { AppearanceSettings } from '../components/theme'
import { useSession } from '../features/auth/session'
import { tutorStatus } from '../features/tutor/api'
import type { User } from '../types/auth'

export default function SettingsPage() {
  const { user } = useSession()
  if (!user) return null
  return <><ProfileForm key={user.id} user={user} /><AppearanceSettings /><ServiceSettings owner={user.id} /><DeleteAccountForm /></>
}

function ServiceSettings({ owner }: { owner: string }) {
  const { hash } = useLocation()
  const panel = useRef<HTMLElement>(null)

  useEffect(() => {
    if (hash === '#ai-services') panel.current?.scrollIntoView()
  }, [hash])

  const tutor = useQuery({ queryKey: ['tutor', owner, 'status'], queryFn: tutorStatus, retry: false })
  const voice = useQuery({ queryKey: ['voice', owner, 'status'], queryFn: voiceStatus, retry: false })
  const deviceVoice = 'speechSynthesis' in window
  const services = [
    { name: 'AI Tutor, quizzes and flashcards', available: tutor.data?.tutor_available, error: tutor.isError, fallback: 'Setup needed' },
    { name: 'Chat backup', available: tutor.data?.backup_available, error: tutor.isError, fallback: 'Optional setup' },
    { name: 'Study library search', available: tutor.data?.retrieval_available, error: tutor.isError,
      fallback: 'Extracted text', enabled: 'Vector search' },
    { name: 'Image questions', available: tutor.data?.vision_available, error: tutor.isError, fallback: 'Setup needed' },
    { name: 'Voice and lecture transcription', available: voice.data?.transcription, error: voice.isError, fallback: 'Use typed questions or captions' },
    { name: 'Spoken answers', available: voice.data?.speech, error: voice.isError,
      fallback: deviceVoice ? 'Device voice' : 'Optional setup', enabled: 'Server audio' },
  ]

  return <section ref={panel} id="ai-services" className="profile-card service-settings" aria-labelledby="ai-services-title">
    <div className="service-settings-heading">
      <h2 id="ai-services-title">AI services</h2>
      <button className="button quiet" type="button" disabled={tutor.isFetching || voice.isFetching}
        onClick={() => { void tutor.refetch(); void voice.refetch() }}>Refresh status</button>
    </div>
    <p className="subdued">See what is configured on this server and which features have a fallback.</p>
    <dl className="service-status-list" aria-live="polite">
      {services.map(({ name, available, error, fallback, enabled }) => <div key={name}>
        <dt>{name}</dt>
        <dd data-ready={available === true}>{error ? 'Status unavailable'
          : available === undefined ? 'Checking…' : available ? (enabled ?? 'Configured') : fallback}</dd>
      </div>)}
    </dl>
  </section>
}

function ProfileForm({ user }: { user: User }) {
  const [name, setName] = useState(user.name)
  const [language, setLanguage] = useState(user.language)
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState<{ error: boolean; text: string } | null>(null)
  const dirty = name.trim() !== user.name || language !== user.language

  return <section className="profile">
    <h1>Settings</h1>
    <p className="subdued">Manage your profile and study preferences.</p>
    <form className="profile-card form-stack" onSubmit={async (event) => {
      event.preventDefault()
      setBusy(true)
      setNotice(null)
      try {
        await updateProfile({ name: name.trim(), language })
        setNotice({ error: false, text: 'Preferences saved.' })
      } catch (failure) {
        setNotice({ error: true, text: errorMessage(failure) })
      } finally {
        setBusy(false)
      }
    }}>
      <label htmlFor="profile-name">Name<input id="profile-name" value={name} maxLength={80} required onChange={(event) => { setName(event.target.value); setNotice(null) }} /></label>
      <label htmlFor="profile-email">Account email<input id="profile-email" value={user.email} readOnly /></label>
      <label htmlFor="profile-language">Tutor language<select id="profile-language" value={language}
        onChange={(event) => { setLanguage(event.target.value === 'hi' ? 'hi' : 'en'); setNotice(null) }}>
        <option value="en">English</option><option value="hi">हिंदी</option>
      </select></label>
      {notice && <div className={'notice' + (notice.error ? ' warning' : '')} role={notice.error ? 'alert' : 'status'}>{notice.text}</div>}
      <button className="button primary" disabled={busy || !dirty || !name.trim()}>{busy ? 'Saving…' : 'Save preferences'}</button>
    </form>
  </section>
}

function DeleteAccountForm() {
  const dialog = useRef<HTMLDialogElement>(null)
  const cache = useQueryClient()
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  return <section className="profile-card">
    <button type="button" className="button quiet" onClick={() => { setError(''); setPassword(''); dialog.current?.showModal() }}>Delete account</button>
    <dialog ref={dialog} className="account-dialog" aria-labelledby="account-delete-title" onCancel={(event) => {
      if (busy) event.preventDefault()
    }}>
      <h2 id="account-delete-title">Delete your account?</h2>
      <p>Your study files, chats, quizzes, plans, and flashcards will be removed.</p>
      <form className="form-stack" onSubmit={async (event) => {
        event.preventDefault()
        setBusy(true); setError('')
        try { await deleteAccount(password); cache.clear() }
        catch (failure) { setError(errorMessage(failure)) }
        finally { setBusy(false) }
      }}>
        <label htmlFor="account-delete-password">Password</label>
        <input id="account-delete-password" type="password" autoComplete="current-password" value={password}
          required onChange={(event) => setPassword(event.target.value)} />
        {error && <div className="notice warning" role="alert">{error}</div>}
        <div>
          <button className="button quiet" type="button" disabled={busy} onClick={() => dialog.current?.close()}>Cancel</button>
          <button className="button" type="submit" disabled={busy || !password}>Permanently delete account</button>
        </div>
      </form>
    </dialog>
  </section>
}