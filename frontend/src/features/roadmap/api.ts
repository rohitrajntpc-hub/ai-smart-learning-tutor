import { api, withAccess } from '../../api/client'

export type Schedule = { goal: string; subject: string; daily_minutes: number; target_date: string; weekdays: number[] }

export type PlanSummary = Schedule & {
  id: string
  timezone: string
  start_date: string
  total_tasks: number
  completed_tasks: number
}

export type Task = {
  id: string
  title: string
  due_date: string
  duration_minutes: number
  topic_label: string | null
  kind: 'review' | 'practice' | 'flashcards' | 'custom'
  priority: 'normal' | 'high'
  document_id: string | null
  source_type: 'pdf' | 'video' | 'youtube' | null
  quiz_id: string | null
  completed_at: string | null
}

export type Plan = PlanSummary & { tasks: Task[]; today: string }
export type TaskFields = Pick<Task, 'title' | 'due_date' | 'duration_minutes'>

const path = '/learning/study-plans'
const planPath = (id: string) => path + '/' + encodeURIComponent(id)

export async function loadPlans(page: number) {
  return (await withAccess(() => api.get<{ items: PlanSummary[]; has_more: boolean }>(path, { params: { page } }))).data
}

export async function loadPlan(id: string) {
  return (await withAccess(() => api.get<Plan>(planPath(id)))).data
}

export async function createPlan(schedule: Schedule) {
  const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'
  return (await withAccess(() => api.post<Plan>(path, { ...schedule, timezone }))).data
}

export async function editPlan(id: string, schedule: Schedule) {
  return (await withAccess(() => api.patch<Plan>(planPath(id), schedule))).data
}

export async function deletePlan(id: string) {
  await withAccess(() => api.delete(planPath(id)))
}

export async function createTask(id: string, fields: TaskFields) {
  return (await withAccess(() => api.post<Plan>(planPath(id) + '/tasks', fields))).data
}

export async function editTask(id: string, taskId: string, fields: Partial<TaskFields> & { completed?: boolean }) {
  return (await withAccess(() => api.patch<Plan>(planPath(id) + '/tasks/' + encodeURIComponent(taskId), fields))).data
}
