import { Check, Monitor, Moon, Palette, Sun, Waves, type LucideIcon } from 'lucide-react'
import { createContext, useContext, useEffect, useId, useLayoutEffect, useRef, useState, type ReactNode } from 'react'

const storageKey = 'tutor-theme'
const systemQuery = '(prefers-color-scheme: dark)'
type Theme = 'system' | 'light' | 'dark' | 'ocean' | 'dusk'
const themes: { id: Theme; label: string; icon: LucideIcon }[] = [
  { id: 'system', label: 'System', icon: Monitor },
  { id: 'light', label: 'Daylight', icon: Sun },
  { id: 'dark', label: 'Forest', icon: Moon },
  { id: 'ocean', label: 'Ocean', icon: Waves },
  { id: 'dusk', label: 'Dusk', icon: Moon },
]

const ThemeContext = createContext<{ theme: Theme; select: (theme: Theme) => void }>({ theme: 'system', select: () => {} })

function supportedTheme(value: string | null): Theme {
  return themes.find(({ id }) => id === value)?.id ?? 'system'
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setTheme] = useState<Theme>(() => {
    try { return supportedTheme(localStorage.getItem(storageKey)) }
    catch { return 'system' }
  })
  const [systemDark, setSystemDark] = useState(() => window.matchMedia(systemQuery).matches)
  const active = theme === 'system' ? (systemDark ? 'dark' : 'light') : theme

  useEffect(() => {
    const media = window.matchMedia(systemQuery)
    const onMedia = (event: MediaQueryListEvent) => setSystemDark(event.matches)
    const onStorage = (event: StorageEvent) => {
      if (event.key === storageKey || event.key === null) setTheme(supportedTheme(event.newValue))
    }
    media.addEventListener('change', onMedia)
    window.addEventListener('storage', onStorage)
    return () => {
      media.removeEventListener('change', onMedia)
      window.removeEventListener('storage', onStorage)
    }
  }, [])

  useLayoutEffect(() => {
    const root = document.documentElement
    root.dataset.theme = active
    root.dataset.colorMode = active === 'light' ? 'light' : 'dark'
    const pageColor = getComputedStyle(root).getPropertyValue('--page').trim()
    if (pageColor) document.querySelector('meta[name="theme-color"]')?.setAttribute('content', pageColor)
  }, [active])

  function select(next: Theme) {
    setTheme(next)
    try { localStorage.setItem(storageKey, next) }
    catch { /* The current theme still applies when browser storage is unavailable. */ }
  }

  return <ThemeContext.Provider value={{ theme, select }}>{children}</ThemeContext.Provider>
}

function ThemeChoices({ onChoose, label = 'Color theme' }: { onChoose?: () => void; label?: string }) {
  const { theme, select } = useContext(ThemeContext)

  return <div className="theme-choices" role="group" aria-label={label}>
    {themes.map(({ id, label, icon: Icon }) => <button key={id} type="button" className="theme-choice"
      data-preview={id} aria-pressed={theme === id} onClick={() => { select(id); onChoose?.() }}>
      <span className="theme-sample" aria-hidden="true"><span /><span /><span /></span>
      <span className="theme-choice-label"><Icon size={16} aria-hidden="true" />{label}
        {theme === id && <Check className="theme-check" size={16} aria-hidden="true" />}
      </span>
    </button>)}
  </div>
}

export function ThemeToggle() {
  const [open, setOpen] = useState(false)
  const id = useId()
  const trigger = useRef<HTMLButtonElement>(null)

  function close() {
    setOpen(false)
    trigger.current?.focus()
  }

  return <div className="theme-control" onBlur={(event) => {
    if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false)
  }} onKeyDown={(event) => {
    if (open && event.key === 'Escape') {
      event.stopPropagation()
      close()
    }
  }}>
    <button ref={trigger} className="icon-button theme-trigger" type="button" onClick={() => setOpen(!open)}
      aria-label="Choose theme" title="Choose theme" aria-expanded={open} aria-controls={id}><Palette size={20} /></button>
    {open && <div id={id} className="theme-popup"><ThemeChoices onChoose={close} /></div>}
  </div>
}

export function AppearanceSettings() {
  return <section className="profile-card appearance-card" aria-labelledby="appearance-title">
    <h2 id="appearance-title">Appearance</h2>
    <p className="subdued">Pick a theme for this browser. System follows your device setting.</p>
    <ThemeChoices />
  </section>
}
