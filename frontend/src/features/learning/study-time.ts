import { useEffect, useMemo } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { dashboardKey, reportStudyTime, type StudyWindow } from './api'

const WINDOW_MS = 30_000
const IDLE_MS = 60_000
const FLUSH_MS = 20_000
const MAX_DELAY_MS = 20 * 60_000

type Bucket = { milliseconds: number; reported: number }
type Buffer = Map<number, Bucket>

function recordInterval(buffer: Buffer, from: number, to: number) {
  while (from < to) {
    const slot = Math.floor(from / WINDOW_MS) * WINDOW_MS
    const end = Math.min(to, slot + WINDOW_MS)
    const bucket = buffer.get(slot) ?? { milliseconds: 0, reported: 0 }
    bucket.milliseconds = Math.min(WINDOW_MS, bucket.milliseconds + end - from)
    buffer.set(slot, bucket)
    from = end
  }
}

function pendingWindows(buffer: Buffer, now: number): StudyWindow[] {
  const pending: StudyWindow[] = []
  for (const [start, bucket] of buffer) {
    if (start < now - MAX_DELAY_MS) {
      buffer.delete(start)
      continue
    }
    const seconds = Math.floor(bucket.milliseconds / 1000)
    if (seconds > bucket.reported) pending.push({ start: start / 1000, active_seconds: seconds })
  }
  return pending
}

function isForeground() {
  return document.visibilityState === 'visible' && document.hasFocus()
}

export function useStudyTime(owner: string | undefined, isLearning: boolean) {
  const cache = useQueryClient()
  const tracker = useMemo(() => ({ buffer: new Map<number, Bucket>(), sending: false }), [owner])

  useEffect(() => {
    if (!owner || !isLearning) return
    const userId = owner
    let lastInput = Date.now()
    let lastSample = lastInput
    let lastFlush = lastInput
    let foreground = isForeground()
    function sample(now: number) {
      if (foreground && now > lastSample && now - lastSample <= 8_000) {
        recordInterval(tracker.buffer, lastSample, Math.min(now, lastInput + IDLE_MS))
      }
      lastSample = now
      foreground = isForeground()
    }
    async function flush() {
      if (tracker.sending) return
      const pending = pendingWindows(tracker.buffer, Date.now())
      if (!pending.length) return
      tracker.sending = true
      try {
        await reportStudyTime(pending)
        for (const item of pending) {
          const bucket = tracker.buffer.get(item.start * 1000)
          if (bucket) bucket.reported = Math.max(bucket.reported, item.active_seconds)
        }
        void cache.invalidateQueries({ queryKey: dashboardKey(userId) })
        void cache.invalidateQueries({ queryKey: ['learning', userId, 'performance'] })
      } catch {
        // The next snapshot can retry the same time windows.
      } finally {
        tracker.sending = false
      }
    }
    function input() {
      sample(Date.now())
      lastInput = lastSample
    }
    function visibilityChanged() {
      sample(Date.now())
      if (foreground) lastInput = lastSample
      else void flush()
    }
    const activityEvents = ['pointerdown', 'keydown', 'wheel', 'touchstart'] as const
    activityEvents.forEach((event) => window.addEventListener(event, input, { passive: true }))
    window.addEventListener('focus', visibilityChanged)
    window.addEventListener('blur', visibilityChanged)
    document.addEventListener('visibilitychange', visibilityChanged)
    const timer = window.setInterval(() => {
      sample(Date.now())
      if (lastSample - lastFlush >= FLUSH_MS) {
        lastFlush = lastSample
        void flush()
      }
    }, 2_500)
    return () => {
      window.clearInterval(timer)
      activityEvents.forEach((event) => window.removeEventListener(event, input))
      window.removeEventListener('focus', visibilityChanged)
      window.removeEventListener('blur', visibilityChanged)
      document.removeEventListener('visibilitychange', visibilityChanged)
      sample(Date.now())
      void flush()
    }
  }, [owner, isLearning, cache, tracker])
}
