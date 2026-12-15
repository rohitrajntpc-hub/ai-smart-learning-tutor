import { useState } from 'react'
import { zodResolver } from '@hookform/resolvers/zod'
import { ArrowLeft, ArrowRight, Check, Eye, EyeOff, LoaderCircle } from 'lucide-react'
import { useForm } from 'react-hook-form'
import { Link, Navigate, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { z } from 'zod'
import { errorMessage, forgotPassword, resetPassword, signIn, signUp } from '../../api/client'
import { Brand } from '../../components/brand'
import { ThemeToggle } from '../../components/theme'
import { useSession } from './session'

type Mode = 'login' | 'register' | 'forgot' | 'reset'
const copy = {
  login: { heading: 'Welcome back.', description: 'Sign in to your learning workspace.', submit: 'Sign in' },
  register: { heading: 'Make room to learn.', description: 'Create your personal learning workspace.', submit: 'Create account' },
  forgot: { heading: 'Reset your password.', description: 'Enter your email and we’ll send you a reset link.', submit: 'Send reset link' },
  reset: { heading: 'Choose a new password.', description: 'Use at least 12 characters for your new password.', submit: 'Set new password' },
}

const fields = z.object({ name: z.string(), email: z.string(), password: z.string() })
type Fields = z.infer<typeof fields>

function schemaFor(mode: Mode) {
  return fields.superRefine((value, context) => {
    const issue = (path: keyof Fields, message: string) => context.addIssue({ code: 'custom', path: [path], message })
    if (mode === 'register' && (!value.name.trim() || value.name.trim().length > 80)) issue('name', 'Enter a name of up to 80 characters.')
    if (mode !== 'reset' && !z.email().safeParse(value.email.trim()).success) issue('email', 'Enter a valid email address.')
    if (mode === 'forgot') return
    if (!value.password || value.password.length > 128) issue('password', 'Enter a password of up to 128 characters.')
    else if (mode !== 'login' && value.password.length < 12) issue('password', 'Use at least 12 characters.')
  })
}

export function AuthPage({ mode }: { mode: Mode }) {
  const { user } = useSession()
  const navigate = useNavigate()
  const location = useLocation()
  const [params] = useSearchParams()
  const token = params.get('token') || ''
  const [visible, setVisible] = useState(false)
  const [sent, setSent] = useState(false)
  const [serverError, setServerError] = useState('')
  const form = useForm<Fields>({
    resolver: zodResolver(schemaFor(mode)),
    defaultValues: { name: '', email: '', password: '' },
  })
  const { errors, isSubmitting } = form.formState
  const text = copy[mode]

  if (user && (mode === 'login' || mode === 'register')) return <Navigate to="/app" replace />

  async function submit(values: Fields) {
    setServerError('')
    const email = values.email.trim()
    try {
      if (mode === 'login') await signIn({ email, password: values.password })
      if (mode === 'register') await signUp({ name: values.name.trim(), email, password: values.password })
      if (mode === 'forgot') {
        await forgotPassword({ email })
        setSent(true)
        return
      }
      if (mode === 'reset') {
        await resetPassword({ token, password: values.password })
        navigate('/login', { replace: true, state: { reset: true } })
        return
      }
      navigate('/app', { replace: true })
    } catch (error) {
      setServerError(errorMessage(error))
    }
  }

  const invalidToken = mode === 'reset' && (token.length < 32 || token.length > 128)

  return <div className="auth-layout">
    <section className="auth-main">
      <header className="auth-header"><Brand /><ThemeToggle /></header>
      <main className="auth-center">
        <div className="auth-content">
          <Link className="back-link" to={mode === 'login' || mode === 'register' ? '/' : '/login'}>
            <ArrowLeft size={16} /> {mode === 'login' || mode === 'register' ? 'Home' : 'Back to sign in'}
          </Link>
          <h1>{sent ? 'Check your inbox.' : text.heading}</h1>
          <p className="subdued">{sent ? 'If an account uses that email, a password reset link will arrive shortly.' : text.description}</p>
          {mode === 'login' && location.state?.reset && <div className="notice" role="status"><Check size={18} /> Password updated. Sign in with your new password.</div>}
          {sent ? <div className="notice" role="status"><Check size={18} /> You can close this page or return to sign in.</div>
            : invalidToken ? <div className="notice warning" role="alert">This reset link is invalid. <Link to="/forgot-password">Request a new link</Link></div>
            : <form className="form-stack" noValidate onSubmit={form.handleSubmit(submit)}>
              {serverError && <div className="notice warning" role="alert">{serverError}</div>}
              {mode === 'register' && <label htmlFor="name">Name
                <input id="name" autoComplete="name" aria-invalid={!!errors.name} aria-describedby={errors.name ? 'name-error' : undefined} {...form.register('name')} />
                {errors.name && <span className="field-error" id="name-error">{errors.name.message}</span>}
              </label>}
              {mode !== 'reset' && <label htmlFor="email">Email
                <input id="email" type="email" autoComplete="email" aria-invalid={!!errors.email} aria-describedby={errors.email ? 'email-error' : undefined} {...form.register('email')} />
                {errors.email && <span className="field-error" id="email-error">{errors.email.message}</span>}
              </label>}
              {mode !== 'forgot' && <div className="field">
                <div className="label-row"><label htmlFor="password">Password</label>
                  {mode === 'login' && <Link to="/forgot-password">Forgot password?</Link>}
                </div>
                <div className="password-input">
                  <input id="password" type={visible ? 'text' : 'password'} autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                    aria-invalid={!!errors.password} aria-describedby={errors.password ? 'password-error' : undefined} {...form.register('password')} />
                  <button className="icon-button" type="button" aria-label={visible ? 'Hide password' : 'Show password'}
                    onClick={() => setVisible(!visible)}>{visible ? <EyeOff size={18} /> : <Eye size={18} />}</button>
                </div>
                {errors.password && <span className="field-error" id="password-error">{errors.password.message}</span>}
              </div>}
              <button className="button primary submit" disabled={isSubmitting}>{text.submit}
                {isSubmitting ? <LoaderCircle className="spinner" size={18} /> : <ArrowRight size={18} />}
              </button>
            </form>}
          {mode === 'login' && <p className="form-switch">New here? <Link to="/register">Create an account</Link></p>}
          {mode === 'register' && <p className="form-switch">Already have an account? <Link to="/login">Sign in</Link></p>}
        </div>
      </main>
    </section>
    <aside className="auth-aside">
      <div className="aside-orbit orbit-one" /><div className="aside-orbit orbit-two" /><div className="aside-orbit orbit-three" />
      <div className="aside-text">
        <span className="aside-marker" aria-hidden="true">✳</span>
        <p>Make time<br />for understanding.</p>
        <span>Study in English or हिंदी.</span>
      </div>
    </aside>
  </div>
}
