import { api, withAccess } from '../../api/client'

export type TopicStatus = 'insufficient' | 'weak' | 'developing' | 'strong'

export type Topic = {
  id: string
  subject: string
  topic: string
  attempt_count: number
  question_count: number
  answered_count: number
  correct_count: number
  incorrect_count: number
  accuracy: number | null
  recent_accuracy: number | null
  change: number | null
  evidence_accuracy: number | null
  evidence_answered_count: number
  basis: 'overall' | 'recent'
  confidence: 'low' | 'moderate' | 'high'
  status: TopicStatus
  last_practiced_at: string
}

export type TopicList = { items: Topic[]; has_more: boolean }

export type Subject = {
  id: string
  subject: string
  attempt_count: number
  answered_count: number
  accuracy: number | null
  practiced_topics: number
}

export type Metric = {
  active_seconds: number
  documents_uploaded: number
  quizzes_completed: number
  quiz_attempts: number
  average_quiz_score: number | null
  streak_days: number
}

export type ActivityEvent = {
  kind: 'document' | 'video' | 'quiz' | 'tutor'
  id: string
  title: string
  occurred_at: string
  attempt_id: string | null
  score: number | null
}

export type Recommendation = {
  kind: 'review_topic' | 'review_attempt' | 'practice_pdf' | 'practice_video' | 'review_cards' | 'add_pdf'
  topic: string | null
  subject: string | null
  quiz_id: string | null
  attempt_id: string | null
  document_id: string | null
  source_type: 'pdf' | 'video' | 'youtube' | null
  due_cards: number
  accuracy: number | null
  answered_count: number
}

export type Dashboard = {
  date: string
  metrics: Metric
  weak_topics: Topic[]
  recent_activity: ActivityEvent[]
  upcoming_tasks: { id: string; plan_id: string; title: string; due_date: string; duration_minutes: number }[]
  recommendation: Recommendation
}

export type DailyPerformance = { day: string; active_seconds: number; attempts: number; average_score: number | null }
export type Performance = {
  days: number
  timezone: string
  points: DailyPerformance[]
  active_seconds: number
  attempt_count: number
  average_score: number | null
  comparison_score: number | null
  change: number | null
}

export type StudyWindow = { start: number; active_seconds: number }

const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'

export const dashboardKey = (owner: string) => ['learning', owner, 'dashboard']

export async function loadDashboard() {
  return (await withAccess(() => api.get<Dashboard>('/analytics/dashboard', { params: { timezone } }))).data
}

export async function loadPerformance(days: number) {
  return (await withAccess(() => api.get<Performance>('/analytics/performance', { params: { days, timezone } }))).data
}

export async function loadSubjects() {
  return (await withAccess(() => api.get<{ items: Subject[] }>('/analytics/subjects'))).data
}

export async function loadTopics(page: number, status?: TopicStatus) {
  return (await withAccess(() => api.get<TopicList>('/learning/progress', { params: { page, status } }))).data
}

export async function reportStudyTime(windows: StudyWindow[]) {
  await withAccess(() => api.post('/learning/activity', { windows }))
}
