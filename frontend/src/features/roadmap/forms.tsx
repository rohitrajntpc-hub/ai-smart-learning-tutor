import { useState, type ReactNode } from 'react'
import { ArrowRight, LoaderCircle } from 'lucide-react'
import type { Plan, Schedule, Task, TaskFields } from './api'

const dayNames = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

function localDate(addDays = 0) {
  const date = new Date()
  date.setDate(date.getDate() + addDays)
  return [date.getFullYear(), date.getMonth() + 1, date.getDate()].map((part) => String(part).padStart(2, '0')).join('-')
}

export function PlanForm({ initial, suggestions, busy, error, prefix, onSave, actions }: {
  initial?: Plan
  suggestions?: string[]
  busy: boolean
  error: string
  prefix: string
  onSave: (values: Schedule) => void
  actions?: ReactNode
}) {
  const [goal, setGoal] = useState(initial?.goal ?? '')
  const [subject, setSubject] = useState(initial?.subject ?? '')
  const [minutes, setMinutes] = useState(String(initial?.daily_minutes ?? 30))
  const [deadline, setDeadline] = useState(initial?.target_date ?? localDate(6))
  const [days, setDays] = useState(initial?.weekdays ?? [1, 2, 3, 4, 5, 6, 7])
  const valid = !!goal.trim() && !!subject.trim() && !!deadline && days.length > 0
    && Number.isInteger(Number(minutes)) && Number(minutes) >= 15 && Number(minutes) <= 180
  return <form className="practice-form" onSubmit={(event) => {
    event.preventDefault()
    if (valid && !busy) onSave({ goal: goal.trim(), subject: subject.trim(), daily_minutes: Number(minutes),
      target_date: deadline, weekdays: [...days].sort((a, b) => a - b) })
  }}>
    <fieldset disabled={busy}>
      <div><label htmlFor={prefix + '-goal'}>Study goal</label>
        <input id={prefix + '-goal'} value={goal} placeholder="Review for my biology exam" maxLength={240} required
          onChange={(event) => setGoal(event.target.value)} /></div>
      <div><label htmlFor={prefix + '-subject'}>Subject</label>
        <input id={prefix + '-subject'} value={subject} placeholder="e.g. Biology" maxLength={80} required
          list={suggestions?.length ? prefix + '-known-subjects' : undefined} onChange={(event) => setSubject(event.target.value)} />
        {!!suggestions?.length && <datalist id={prefix + '-known-subjects'}>{suggestions.map((name) => <option key={name} value={name} />)}</datalist>}</div>
      <div className="practice-fields">
        <div><label htmlFor={prefix + '-minutes'}>Minutes per study day</label><input id={prefix + '-minutes'} type="number"
          min={15} max={180} step={1} required value={minutes} onChange={(event) => setMinutes(event.target.value)} /></div>
        <div><label htmlFor={prefix + '-deadline'}>Target date</label><input id={prefix + '-deadline'} type="date"
          min={initial?.target_date && initial.target_date < localDate() ? undefined : localDate()} required
          value={deadline} onChange={(event) => setDeadline(event.target.value)} /></div>
      </div>
      <fieldset className="roadmap-weekdays">
        <legend>Study days</legend>
        <div>{dayNames.map((day, index) => {
          const value = index + 1
          const checked = days.includes(value)
          return <label className={checked ? 'selected' : ''} key={day}>
            <input type="checkbox" checked={checked} onChange={() =>
              setDays(checked ? days.filter((item) => item !== value) : [...days, value])} />{day}
          </label>
        })}</div>
      </fieldset>
      {initial && <p className="practice-note">Changing the schedule rebuilds open tasks and keeps finished ones.</p>}
    </fieldset>
    {error && <div className="notice warning" role="alert">{error}</div>}
    <div className="practice-form-actions">
      {actions}
      <button className="button primary" type="submit" disabled={busy || !valid}>
        {busy ? <><LoaderCircle className="spinner" size={17} />Saving…</> : <>{initial ? 'Save plan' : 'Generate roadmap'} <ArrowRight size={17} /></>}
      </button>
    </div>
  </form>
}

export function TaskForm({ plan, task, busy, error, onSave, onCancel }: {
  plan: Plan
  task?: Task
  busy: boolean
  error: string
  onSave: (values: TaskFields) => void
  onCancel: () => void
}) {
  const [title, setTitle] = useState(task?.title ?? '')
  const [day, setDay] = useState(task?.due_date ?? (plan.today <= plan.target_date ? plan.today : plan.target_date))
  const [minutes, setMinutes] = useState(String(task?.duration_minutes ?? 15))
  const valid = !!title.trim() && !!day && Number.isInteger(Number(minutes)) && Number(minutes) >= 5 && Number(minutes) <= 180
  return <form className="practice-form" onSubmit={(event) => {
    event.preventDefault()
    if (valid && !busy) onSave({ title: title.trim(), due_date: day, duration_minutes: Number(minutes) })
  }}>
    <fieldset disabled={busy}>
      <div><label htmlFor="roadmap-task-title">Task name</label>
        <input id="roadmap-task-title" value={title} maxLength={160} required onChange={(event) => setTitle(event.target.value)} /></div>
      <div className="practice-fields">
        <div><label htmlFor="roadmap-task-date">Study date</label><input id="roadmap-task-date" type="date" required
          min={plan.start_date} max={plan.target_date} value={day} onChange={(event) => setDay(event.target.value)} /></div>
        <div><label htmlFor="roadmap-task-minutes">Minutes</label><input id="roadmap-task-minutes" type="number" min={5} max={180}
          required value={minutes} onChange={(event) => setMinutes(event.target.value)} /></div>
      </div>
    </fieldset>
    {error && <div className="notice warning" role="alert">{error}</div>}
    <div className="practice-form-actions">
      <button className="button quiet" type="button" onClick={onCancel} disabled={busy}>Cancel</button>
      <button className="button primary" type="submit" disabled={!valid || busy}>{task ? 'Save task' : 'Add task'}</button>
    </div>
  </form>
}
