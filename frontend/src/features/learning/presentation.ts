import type { ActivityEvent, TopicStatus } from './api'

export const topicStates: Record<TopicStatus, string> = {
  insufficient: 'More practice needed', weak: 'Needs review', developing: 'Developing', strong: 'Strong',
}

export function percentage(value: number | null) {
  return value === null ? '—' : new Intl.NumberFormat(undefined, { maximumFractionDigits: 1 }).format(value) + '%'
}

export function duration(seconds: number) {
  if (seconds < 60) return seconds + 's'
  const minutes = Math.floor(seconds / 60)
  return minutes >= 60 ? Math.floor(minutes / 60) + 'h ' + minutes % 60 + 'm' : minutes + 'm'
}

export function calendarDay(day: string, kind: 'short' | 'long' = 'short') {
  return new Intl.DateTimeFormat(undefined, {
    month: kind, day: 'numeric', ...(kind === 'long' ? { weekday: 'long' as const } : {}), timeZone: 'UTC',
  }).format(new Date(day + 'T12:00:00Z'))
}

export function eventTime(timestamp: string) {
  return new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(timestamp))
}

export function activityPath(event: ActivityEvent) {
  const params = new URLSearchParams({ id: event.id })
  if (event.kind === 'quiz') {
    if (event.attempt_id) params.set('attempt', event.attempt_id)
    return '/app/quizzes?' + params
  }
  const path = { document: '/app/documents', video: '/app/videos', tutor: '/app/tutor' }[event.kind]
  return path + '?' + params
}
