import { useEffect, useRef, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { BarChart3, ClipboardList, Code2, FileText, Layers3, LayoutDashboard, Map, Mic, LoaderCircle, LogOut, Menu, Settings2, Shield, Sparkles, Video, X } from 'lucide-react'
import { NavLink, Navigate, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { errorMessage, signOut } from '../api/client'
import { Brand } from '../components/brand'
import { ThemeToggle } from '../components/theme'
import { useSession } from '../features/auth/session'
import { useStudyTime } from '../features/learning/study-time'

export function Workspace() {
  const { user, loading, connectionError, retry } = useSession()
  const [menu, setMenu] = useState(false)
  const [signingOut, setSigningOut] = useState(false)
  const [error, setError] = useState('')
  const toggle = useRef<HTMLButtonElement>(null)
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const location = useLocation()
  const section = location.pathname.split('/')[2]
  useStudyTime(user?.id, ['tutor', 'documents', 'quizzes', 'roadmap', 'flashcards', 'voice', 'videos', 'coding'].includes(section))

  useEffect(() => {
    const close = (event: KeyboardEvent) => {
      if (event.key === 'Escape' && menu) {
        setMenu(false)
        toggle.current?.focus()
      }
    }
    window.addEventListener('keydown', close)
    return () => window.removeEventListener('keydown', close)
  }, [menu])

  if (loading) return <div className="center-state" role="status"><LoaderCircle size={22} className="spinner" /> Opening your workspace…</div>
  if (!user && connectionError) return <main className="center-state"><p>Could not connect to the tutor.</p><button className="button primary" onClick={retry}>Try again</button></main>
  if (!user) return <Navigate to="/login" replace />

  async function logout() {
    setSigningOut(true)
    setError('')
    try {
      await signOut()
      queryClient.clear()
      navigate('/login', { replace: true })
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setSigningOut(false)
    }
  }

  const title = { settings: 'Settings', documents: 'My Documents', tutor: 'AI Tutor', quizzes: 'Quiz Practice', analytics: 'Learning Analytics', roadmap: 'Learning Roadmap', flashcards: 'Flashcards', voice: 'Voice Tutor', videos: 'Video Learning', coding: 'Coding Tutor', admin: 'Administration' }[section] || 'Overview'
  return <div className="workspace">
    <a className="skip-link" href="#main">Skip navigation</a>
    <aside className={'side-nav' + (menu ? ' is-open' : '')} id="workspace-navigation">
      <div className="sidebar-brand"><Brand to="/app" /></div>
      <nav aria-label="Workspace" onClick={() => setMenu(false)}>
        <NavLink end to="/app"><LayoutDashboard size={19} />Overview</NavLink>
        <NavLink to="/app/tutor"><Sparkles size={19} />AI Tutor</NavLink>
        <NavLink to="/app/documents"><FileText size={19} />My Documents</NavLink>
        <NavLink to="/app/videos"><Video size={19} />Video Learning</NavLink>
        <NavLink to="/app/quizzes"><ClipboardList size={19} />Quiz Practice</NavLink>
        <NavLink to="/app/roadmap"><Map size={19} />Learning Roadmap</NavLink>
        <NavLink to="/app/flashcards"><Layers3 size={19} />Flashcards</NavLink>
        <NavLink to="/app/voice"><Mic size={19} />Voice Tutor</NavLink>
        <NavLink to="/app/coding"><Code2 size={19} />Coding Tutor</NavLink>
        <NavLink to="/app/analytics"><BarChart3 size={19} />Analytics</NavLink>
        {user.role === 'admin' && <NavLink to="/app/admin"><Shield size={19} />Administration</NavLink>}
        <NavLink to="/app/settings"><Settings2 size={19} />Settings</NavLink>
      </nav>
      <div className="side-account">
        <div className="account-avatar" aria-hidden="true">{Array.from(user.name)[0]?.toLocaleUpperCase()}</div>
        <div className="account-name"><strong>{user.name}</strong><small>{user.email}</small></div>
        <button className="icon-button" aria-label="Sign out" title="Sign out" disabled={signingOut} onClick={logout}><LogOut size={18} /></button>
      </div>
    </aside>
    <div className="workspace-content">
      <header className="workspace-top">
        <div>
          <button className="icon-button mobile-toggle" ref={toggle} aria-expanded={menu} aria-controls="workspace-navigation"
            aria-label={menu ? 'Close navigation' : 'Open navigation'} onClick={() => setMenu(!menu)}>{menu ? <X size={21} /> : <Menu size={21} />}</button>
          <span>{title}</span>
        </div>
        <ThemeToggle />
      </header>
      <main className="workspace-main" id="main">
        {error && <div role="alert" className="notice warning">{error}</div>}
        <Outlet />
      </main>
    </div>
  </div>
}
