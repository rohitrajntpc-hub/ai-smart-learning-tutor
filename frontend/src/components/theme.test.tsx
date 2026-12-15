import { act, cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { AppearanceSettings, ThemeProvider, ThemeToggle } from './theme'

const system = new EventTarget()
let systemDark = false

beforeEach(() => {
  systemDark = false
  vi.stubGlobal('matchMedia', () => ({
    matches: systemDark,
    addEventListener: system.addEventListener.bind(system),
    removeEventListener: system.removeEventListener.bind(system),
  }))
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  localStorage.clear()
  delete document.documentElement.dataset.theme
  delete document.documentElement.dataset.colorMode
})

it('shares the selected theme between the palette and Settings and restores it on mount', async () => {
  const user = userEvent.setup()
  const first = render(<ThemeProvider><ThemeToggle /><AppearanceSettings /></ThemeProvider>)
  const palette = screen.getByRole('button', { name: 'Choose theme' })
  await user.click(palette)
  await user.click(screen.getAllByRole('button', { name: 'Ocean' })[0])
  expect(document.documentElement.dataset.theme).toBe('ocean')
  expect(document.documentElement.dataset.colorMode).toBe('dark')
  expect(palette.getAttribute('aria-expanded')).toBe('false')
  expect(document.activeElement).toBe(palette)
  expect(screen.getByRole('button', { name: 'Ocean' }).getAttribute('aria-pressed')).toBe('true')
  first.unmount()

  render(<ThemeProvider><AppearanceSettings /></ThemeProvider>)
  expect(screen.getByRole('button', { name: 'Ocean' }).getAttribute('aria-pressed')).toBe('true')
  await user.click(screen.getByRole('button', { name: 'Daylight' }))
  expect(document.documentElement.dataset.theme).toBe('light')
  expect(localStorage.getItem('tutor-theme')).toBe('light')
})

it('follows OS updates in System mode and preserves an explicit theme', async () => {
  const user = userEvent.setup()
  render(<ThemeProvider><AppearanceSettings /></ThemeProvider>)
  expect(screen.getByRole('button', { name: 'System' }).getAttribute('aria-pressed')).toBe('true')
  const change = (matches: boolean) => act(() => {
    systemDark = matches
    system.dispatchEvent(Object.assign(new Event('change'), { matches }))
  })
  change(true)
  expect(document.documentElement.dataset.theme).toBe('dark')
  await user.click(screen.getByRole('button', { name: 'Dusk' }))
  change(false)
  expect(document.documentElement.dataset.theme).toBe('dusk')
  await user.click(screen.getByRole('button', { name: 'System' }))
  expect(document.documentElement.dataset.theme).toBe('light')
  expect(localStorage.getItem('tutor-theme')).toBe('system')
})
