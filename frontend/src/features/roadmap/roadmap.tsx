import '../practice.css'
import { useEffect, useMemo, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, ArrowRight, CalendarDays, CircleCheck, Clock3, LoaderCircle, Pencil, Plus, Target, Trash2 } from 'lucide-react'
import { Link, useSearchParams } from 'react-router-dom'
import { errorMessage } from '../../api/client'
import { useSession } from '../auth/session'
import { loadSubjects } from '../learning/api'
import { calendarDay } from '../learning/presentation'
import { createPlan, createTask, deletePlan, editPlan, editTask, loadPlan, loadPlans, type Plan, type Schedule, type Task, type TaskFields } from './api'
import { PlanForm, TaskForm } from './forms'

function monday(day: string) {
  const date = new Date(day + 'T12:00:00Z')
  date.setUTCDate(date.getUTCDate() - (date.getUTCDay() + 6) % 7)
  return date.toISOString().slice(0, 10)
}

function endOfWeek(day: string) {
  const date = new Date(day + 'T12:00:00Z')
  date.setUTCDate(date.getUTCDate() + 6)
  return date.toISOString().slice(0, 10)
}

function weeksFor(tasks: Task[]) {
  const groups = new Map<string, Task[]>()
  for (const task of tasks) {
    const first = monday(task.due_date)
    const group = groups.get(first) ?? []
    group.push(task)
    groups.set(first, group)
  }
  return Array.from(groups, ([first, items]) => ({ first, items }))
}

export default function LearningRoadmap() {
  const { user } = useSession()
  const owner = user?.id ?? ''
  const cache = useQueryClient()
  const root = ['roadmap', owner]
  const [params, setParams] = useSearchParams()
  const id = params.get('id')
  const [page, setPage] = useState(1)
  const [createBusy, setCreateBusy] = useState(false)
  const [error, setError] = useState('')
  const live = useRef(false)

  useEffect(() => { live.current = true; return () => { live.current = false } }, [])
  const plans = useQuery({ queryKey: [...root, 'list', page], queryFn: () => loadPlans(page), retry: false })
  const selected = useQuery({ queryKey: [...root, 'plan', id], queryFn: () => loadPlan(id!), enabled: !!id, retry: false })
  const subjects = useQuery({ queryKey: ['learning', owner, 'subjects'], queryFn: loadSubjects })
  const suggestions = subjects.data?.items.map((item) => item.subject)

  function saved(plan: Plan) {
    if (!live.current) return
    cache.setQueryData([...root, 'plan', plan.id], plan)
    void cache.invalidateQueries({ queryKey: [...root, 'list'] })
    void cache.invalidateQueries({ queryKey: ['learning', owner, 'dashboard'] })
  }

  async function build(schedule: Schedule) {
    if (createBusy) return
    setCreateBusy(true)
    setError('')
    try {
      const plan = await createPlan(schedule)
      if (live.current) {
        saved(plan)
        setPage(1)
        setParams({ id: plan.id })
      }
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setCreateBusy(false)
    }
  }

  return <section className="practice-page roadmap-page">
    <header className="practice-heading">
      <div><h1>Learning Roadmap</h1><p className="subdued">Turn a goal into a schedule you can adjust as you study.</p></div>
      {id && <button className="button quiet" onClick={() => { setError(''); setParams({}) }}><Plus size={18} />New plan</button>}
    </header>
    <div className="practice-layout">
      <aside className="practice-panel practice-sidebar" aria-label="Study plans">
        <h2>Your plans</h2>
        {plans.isPending && <p className="practice-empty" role="status">Loading plans…</p>}
        {plans.isError && <p className="notice warning" role="alert">{errorMessage(plans.error)}
          <button className="text-link" onClick={() => void plans.refetch()}>Try again</button></p>}
        {plans.data?.items.length === 0 && <p className="practice-empty">Your roadmaps will appear here.</p>}
        {!!plans.data?.items.length && <ul className="practice-list">
          {plans.data.items.map((item) => <li key={item.id}>
            <button aria-current={id === item.id ? 'true' : undefined} type="button" onClick={() => setParams({ id: item.id })}>
              <span><strong>{item.goal}</strong><small>{item.subject} · {item.completed_tasks} of {item.total_tasks} done</small></span>
              <ArrowRight aria-hidden="true" size={16} />
            </button>
          </li>)}
        </ul>}
        {(page > 1 || plans.data?.has_more) && <div className="practice-pagination">
          <button className="icon-button" aria-label="Previous plans" disabled={page <= 1} onClick={() => setPage(page - 1)}><ArrowLeft size={16} /></button>
          <span>Page {page}</span>
          <button className="icon-button" aria-label="More plans" disabled={!plans.data?.has_more} onClick={() => setPage(page + 1)}><ArrowRight size={16} /></button>
        </div>}
      </aside>
      {!id ? <div className="practice-panel">
        <h2>Build a study plan</h2>
        <p className="subdued">Choose the time you have. Topics that need review get priority when you have quiz results.</p>
        <PlanForm prefix="new-roadmap" suggestions={suggestions} busy={createBusy} error={error} onSave={(values) => void build(values)} />
      </div> : <>
        {selected.isPending && <div className="practice-empty" role="status"><LoaderCircle size={20} className="spinner" />Loading your plan…</div>}
        {selected.isError && <div className="notice warning" role="alert">{errorMessage(selected.error)}
          <button className="text-link" onClick={() => void selected.refetch()}>Try again</button></div>}
        {selected.data && <ActiveRoadmap key={id} plan={selected.data} suggestions={suggestions} onSave={saved} onDeleted={() => {
          cache.removeQueries({ queryKey: [...root, 'plan', id] })
          void cache.invalidateQueries({ queryKey: [...root, 'list'] })
          void cache.invalidateQueries({ queryKey: ['learning', owner, 'dashboard'] })
          setPage(1)
          setParams({})
        }} />}
      </>}
    </div>
  </section>
}

function ActiveRoadmap({ plan, suggestions, onSave, onDeleted }: {
  plan: Plan; suggestions?: string[]; onSave: (plan: Plan) => void; onDeleted: () => void
}) {
  const groups = useMemo(() => weeksFor(plan.tasks), [plan.tasks])
  const [activeWeek, setActiveWeek] = useState(monday(plan.today))
  const [dialogMode, setDialogMode] = useState<'plan' | 'task' | 'delete'>('plan')
  const [task, setTask] = useState<Task>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const dialog = useRef<HTMLDialogElement>(null)
  const bestIndex = groups.findIndex((item) => item.first === activeWeek)
  const firstAhead = groups.findIndex((item) => item.first >= monday(plan.today))
  const index = bestIndex >= 0 ? bestIndex : Math.max(firstAhead, 0)
  const week = groups[index]
  const weekCompleted = week?.items.filter((item) => item.completed_at).length ?? 0
  const high = week?.items.filter((item) => item.priority === 'high') ?? []
  const topics = [...new Set((high.length ? high : week?.items ?? []).map((item) => item.topic_label).filter(Boolean))].slice(0, 3)
  const totalProgress = plan.total_tasks ? Math.round(100 * plan.completed_tasks / plan.total_tasks) : 0

  function open(mode: 'plan' | 'task' | 'delete', selected?: Task) {
    setError('')
    setDialogMode(mode)
    setTask(selected)
    dialog.current?.showModal()
  }

  async function save(work: () => Promise<Plan>, close = false) {
    if (busy) return
    setBusy(true)
    setError('')
    try {
      onSave(await work())
      if (close) dialog.current?.close()
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setBusy(false)
    }
  }

  async function remove() {
    setBusy(true)
    setError('')
    try {
      await deletePlan(plan.id)
      dialog.current?.close()
      onDeleted()
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setBusy(false)
    }
  }

  return <div className="roadmap-detail">
    <section className="practice-panel roadmap-summary" aria-labelledby="plan-goal">
      <header><div><span className="practice-kicker">{plan.subject}</span><h2 id="plan-goal">{plan.goal}</h2></div>
        <span className="practice-symbol"><Target size={22} /></span></header>
      <p className="subdued">{plan.daily_minutes} minutes per study day · Target {calendarDay(plan.target_date, 'long')}</p>
      <div className="roadmap-progress-label"><span>{plan.completed_tasks} of {plan.total_tasks} tasks complete</span><strong>{totalProgress}%</strong></div>
      <progress aria-label="Roadmap completion" max={plan.total_tasks || 1} value={plan.completed_tasks} />
      <div className="practice-form-actions roadmap-actions">
        <button className="button quiet" disabled={busy} onClick={() => open('plan')}><Pencil size={16} />Edit plan</button>
        <button className="button primary" disabled={busy} onClick={() => open('task')}><Plus size={17} />Add task</button>
        <button className="icon-button practice-danger" disabled={busy} aria-label="Delete plan" title="Delete plan" onClick={() => open('delete')}><Trash2 size={18} /></button>
      </div>
    </section>
    {error && !dialog.current?.open && <div className="notice warning" role="alert">{error}</div>}
    {week ? <section className="practice-panel roadmap-week" aria-labelledby="roadmap-week-title">
      <header>
        <div><span className="practice-kicker">Week {index + 1} of {groups.length}</span>
          <h2 id="roadmap-week-title">{calendarDay(week.first)} – {calendarDay(endOfWeek(week.first))}</h2></div>
        <div className="practice-pagination">
          <button className="icon-button" disabled={index === 0} aria-label="Previous week" onClick={() => setActiveWeek(groups[index - 1].first)}><ArrowLeft size={17} /></button>
          <button className="icon-button" disabled={index === groups.length - 1} aria-label="Next week" onClick={() => setActiveWeek(groups[index + 1].first)}><ArrowRight size={17} /></button>
        </div>
      </header>
      <div className="roadmap-week-goal">
        <h3>Weekly goal</h3>
        <p>{topics.length ? 'Focus on ' + topics.join(', ') + '.' : 'Complete your planned practice.'}</p>
        <span>{weekCompleted} of {week.items.length} tasks · {week.items.reduce((sum, item) => sum + item.duration_minutes, 0)} planned minutes</span>
      </div>
      <ul className="roadmap-task-list">
        {week.items.map((item) => <TaskRow key={item.id} item={item} busy={busy} onEdit={() => open('task', item)}
          onToggle={(completed) => void save(() => editTask(plan.id, item.id, { completed }))} />)}
      </ul>
    </section> : <div className="practice-panel practice-empty"><CalendarDays size={26} /><p>No tasks are scheduled yet.</p></div>}
    <dialog className="practice-dialog" ref={dialog} aria-labelledby="roadmap-dialog-title" onCancel={(event) => {
      if (busy) event.preventDefault()
    }} onClose={() => setError('')}>
      <h2 id="roadmap-dialog-title">{dialogMode === 'plan' ? 'Edit study plan' : dialogMode === 'delete' ? 'Delete this plan?' : task ? 'Edit task' : 'Add task'}</h2>
      {dialogMode === 'plan' && <PlanForm key={plan.id + plan.target_date} prefix="edit-roadmap" initial={plan} suggestions={suggestions}
        busy={busy} error={error} onSave={(values) => void save(() => editPlan(plan.id, values), true)}
        actions={<button className="button quiet" type="button" disabled={busy} onClick={() => dialog.current?.close()}>Cancel</button>} />}
      {dialogMode === 'task' && <TaskForm key={task?.id ?? 'new-task'} plan={plan} task={task} error={error} busy={busy}
        onCancel={() => dialog.current?.close()} onSave={(values: TaskFields) =>
          void save(() => task ? editTask(plan.id, task.id, values) : createTask(plan.id, values), true)} />}
      {dialogMode === 'delete' && <>
        <p className="subdued">This removes the roadmap and its study tasks.</p>
        {error && <div className="notice warning" role="alert">{error}</div>}
        <div className="practice-form-actions">
          <button className="button quiet" disabled={busy} onClick={() => dialog.current?.close()}>Cancel</button>
          <button className="button practice-delete" disabled={busy} onClick={() => void remove()}>Delete plan</button>
        </div>
      </>}
    </dialog>
  </div>
}

function TaskRow({ item, busy, onEdit, onToggle }: { item: Task; busy: boolean; onEdit: () => void; onToggle: (value: boolean) => void }) {
  const completed = item.completed_at !== null
  const sourcePath = item.source_type === 'pdf' ? '/app/documents' : '/app/videos'
  const link = item.kind === 'review' && item.document_id ? sourcePath + '?' + new URLSearchParams({ id: item.document_id })
    : item.kind === 'practice' ? item.quiz_id ? '/app/quizzes?' + new URLSearchParams({ id: item.quiz_id }) : '/app/quizzes'
    : item.kind === 'flashcards' ? '/app/flashcards' : null
  const label = item.kind === 'review' ? 'Open source' : item.kind === 'practice' ? 'Open quiz practice' : 'Open flashcards'
  return <li className={completed ? 'done' : ''}>
    <label className="roadmap-task-check"><input type="checkbox" aria-label={(completed ? 'Reopen ' : 'Complete ') + item.title}
      checked={completed} disabled={busy} onChange={(event) => onToggle(event.target.checked)} /></label>
    <div className="roadmap-task-info">
      <strong>{item.title}</strong>
      <small><Clock3 size={14} />{item.duration_minutes} min <span>·</span> {calendarDay(item.due_date)}
        {completed ? <CircleCheck size={14} aria-label="Completed" /> : item.priority === 'high' ? <span className="roadmap-priority">Priority review</span> : null}</small>
      {link && <Link className="text-link" to={link}>{label}</Link>}
    </div>
    <button className="icon-button" disabled={busy} type="button" aria-label={'Edit ' + item.title} title="Edit task" onClick={onEdit}><Pencil size={17} /></button>
  </li>
}
