import './learning.css'
import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, ArrowRight, BarChart3, Clock3, LoaderCircle, Target } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Link, useSearchParams } from 'react-router-dom'
import { errorMessage } from '../../api/client'
import { useSession } from '../auth/session'
import { loadPerformance, loadSubjects, loadTopics, type Performance, type TopicStatus } from './api'
import { calendarDay, duration, percentage, topicStates } from './presentation'

const periods = [7, 30, 90]
const filters: { key: 'all' | TopicStatus; label: string }[] = [
  { key: 'all', label: 'All topics' }, { key: 'weak', label: 'Needs review' },
  { key: 'strong', label: 'Strong' }, { key: 'developing', label: 'Developing' },
  { key: 'insufficient', label: 'More practice needed' },
]

export default function LearningAnalytics() {
  const { user } = useSession()
  const root = ['learning', user?.id]
  const [params, setParams] = useSearchParams()
  const [days, setDays] = useState(30)
  const [page, setPage] = useState(1)
  const requestedStatus = params.get('topics')
  const filter = filters.find((item) => item.key === requestedStatus)?.key ?? 'all'

  const performance = useQuery({ queryKey: [...root, 'performance', days], queryFn: () => loadPerformance(days), retry: false })
  const subjects = useQuery({ queryKey: [...root, 'subjects'], queryFn: loadSubjects, retry: false })
  const topics = useQuery({
    queryKey: [...root, 'topics', page, filter], queryFn: () => loadTopics(page, filter === 'all' ? undefined : filter), retry: false,
  })

  return <section className="learning-analytics">
    <Link className="back-link learning-back" to="/app"><ArrowLeft size={17} />Overview</Link>
    <header className="learning-analytics-heading">
      <div><h1>Learning Analytics</h1><p className="subdued">See how your quiz results and study time change as you practice.</p></div>
      <div className="learning-segmented" role="group" aria-label="Analytics period">
        {periods.map((period) => <button key={period} aria-pressed={period === days} onClick={() => setDays(period)}
          aria-label={'Last ' + period + ' days'}>{period} days</button>)}
      </div>
    </header>
    {performance.isPending && <div className="learning-fallback" role="status"><LoaderCircle size={20} className="spinner" />Loading trends…</div>}
    {performance.isError && <AnalyticsError error={performance.error} retry={() => void performance.refetch()} />}
    {performance.data && <Charts data={performance.data} />}
    <section className="learning-panel learning-subjects" aria-labelledby="subject-results">
      <header><h2 id="subject-results">Subject accuracy</h2></header>
      {subjects.isPending && <p className="learning-empty" role="status">Loading subjects…</p>}
      {subjects.isError && <AnalyticsError error={subjects.error} retry={() => void subjects.refetch()} />}
      {subjects.data?.items.length === 0 && <p className="learning-empty">Submit a quiz to see how you’re doing by subject.</p>}
      {!!subjects.data?.items.length && <ul>
        {subjects.data.items.map((subject) => <li key={subject.id}>
          <div><strong>{subject.subject}</strong><small>{subject.attempt_count} {subject.attempt_count === 1 ? 'attempt' : 'attempts'} · {subject.answered_count} answered</small></div>
          {subject.accuracy === null ? <span className="learning-no-accuracy">No answers yet</span>
            : <progress aria-label={subject.subject + ' accuracy'} max={100} value={subject.accuracy} />}
          <strong>{percentage(subject.accuracy)}</strong>
        </li>)}
      </ul>}
    </section>
    <section className="learning-panel learning-topics" aria-labelledby="topic-results">
      <header><div><h2 id="topic-results">Topic progress</h2><p>Accuracy uses answered questions. Recent practice can change a topic’s assessment.</p></div></header>
      <details className="learning-assessment">
        <summary>How topics are assessed</summary>
        <p>Assessments start after two attempts and four answered questions. Below 70% needs review, and 85% or above is strong.
          The latest two attempts take priority when they include at least four answered questions.</p>
      </details>
      <div className="learning-segmented learning-filters" role="group" aria-label="Filter by topic status">
        {filters.map((item) => <button key={item.key} aria-pressed={item.key === filter} onClick={() => {
          setPage(1)
          setParams(item.key === 'all' ? {} : { topics: item.key })
        }}>{item.label}</button>)}
      </div>
      {topics.isPending && <p className="learning-empty" role="status">Loading topics…</p>}
      {topics.isError && <AnalyticsError error={topics.error} retry={() => void topics.refetch()} />}
      {topics.data?.items.length === 0 && <p className="learning-empty">
        {filter === 'all' ? 'Your practiced topics appear after you submit quizzes.' : 'No topics match this filter.'}</p>}
      {!!topics.data?.items.length && <div className="learning-topic-table table-scroll">
        <table>
          <thead><tr><th scope="col">Topic</th><th scope="col">Accuracy</th><th scope="col">Evidence</th><th scope="col">Assessment</th></tr></thead>
          <tbody>{topics.data.items.map((item) => <tr key={item.id}>
            <th scope="row">{item.topic}<small>{item.subject}</small></th>
            <td><strong>{percentage(item.evidence_accuracy)}</strong><small>{item.basis === 'recent' ? 'Recent attempts' : 'Overall'}</small></td>
            <td>{item.answered_count} answered<small>{item.attempt_count} {item.attempt_count === 1 ? 'attempt' : 'attempts'}</small></td>
            <td><span className={'learning-state ' + item.status}>{topicStates[item.status]}</span>
              {item.change !== null && <small>{item.change > 0 ? '+' : ''}{item.change} pp since prior attempts</small>}</td>
          </tr>)}</tbody>
        </table>
      </div>}
      {(page > 1 || topics.data?.has_more) && <div className="learning-pagination">
        <button className="icon-button" disabled={page === 1} aria-label="Previous topics" onClick={() => setPage(page - 1)}><ArrowLeft size={17} /></button>
        <span>Page {page}</span>
        <button className="icon-button" disabled={!topics.data?.has_more} aria-label="More topics" onClick={() => setPage(page + 1)}><ArrowRight size={17} /></button>
      </div>}
    </section>
  </section>
}

function AnalyticsError({ error, retry }: { error: unknown; retry: () => void }) {
  return <div className="notice warning learning-error" role="alert">{errorMessage(error)}
    <button className="text-link" onClick={retry}>Try again</button></div>
}

const tooltipStyle = {
  backgroundColor: 'var(--surface)', color: 'var(--ink)', border: '1px solid var(--line)', borderRadius: 10, fontSize: '.82rem',
}

function Charts({ data }: { data: Performance }) {
  const scoreText = percentage(data.average_score)
  const delta = data.change
  return <>
    <div className="learning-chart-grid">
      <section className="learning-panel learning-chart-panel" aria-labelledby="quiz-trend">
        <header><div><h2 id="quiz-trend">Quiz scores</h2><p>{data.attempt_count} {data.attempt_count === 1 ? 'attempt' : 'attempts'} in this period</p></div>
          <span className="metric-icon"><Target size={18} /></span>
        </header>
        <div className="learning-trend-total"><strong>{scoreText}</strong><span>Average score</span></div>
        {delta !== null && <p className={'learning-delta ' + (delta < 0 ? 'negative' : '')}>
          {delta > 0 ? '+' : ''}{delta} percentage points from the previous period</p>}
        {data.attempt_count > 0 ? <div className="learning-chart">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={data.points} margin={{ right: 11, top: 12, left: 3, bottom: 3 }}>
              <CartesianGrid vertical={false} stroke="var(--line)" />
              <XAxis dataKey="day" tickFormatter={(value: string) => calendarDay(value)} tick={{ fill: 'var(--muted)', fontSize: 11 }}
                minTickGap={25} axisLine={false} tickLine={false} />
              <YAxis domain={[0, 100]} width={43} tickFormatter={(value: number) => value + '%'}
                tick={{ fill: 'var(--muted)', fontSize: 11 }} axisLine={false} tickLine={false} />
              <Tooltip labelFormatter={(label) => typeof label === 'string' ? calendarDay(label, 'long') : ''} contentStyle={tooltipStyle}
                formatter={(value) => typeof value === 'number' ? percentage(value) : '—'} />
              <Line dataKey="average_score" name="Average score" stroke="var(--link)" strokeWidth={2.6}
                dot={{ r: 3, fill: 'var(--link)' }} activeDot={{ r: 5 }} connectNulls isAnimationActive={false} />
            </LineChart>
          </ResponsiveContainer>
        </div> : <div className="learning-chart-empty"><BarChart3 size={28} strokeWidth={1.5} /><span>Submit a quiz to start your score trend.</span>
          <Link to="/app/quizzes" className="text-link">Open Quiz Practice</Link></div>}
      </section>
      <section className="learning-panel learning-chart-panel" aria-labelledby="time-trend">
        <header><div><h2 id="time-trend">Active study time</h2><p>Time recorded in Documents, Tutor, and Quiz Practice</p></div>
          <span className="metric-icon"><Clock3 size={18} /></span>
        </header>
        <div className="learning-trend-total"><strong>{duration(data.active_seconds)}</strong><span>In this period</span></div>
        {data.active_seconds > 0 ? <div className="learning-chart">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data.points} margin={{ right: 11, top: 12, left: 3, bottom: 3 }}>
              <CartesianGrid vertical={false} stroke="var(--line)" />
              <XAxis dataKey="day" tickFormatter={(value: string) => calendarDay(value)} tick={{ fill: 'var(--muted)', fontSize: 11 }}
                minTickGap={25} axisLine={false} tickLine={false} />
              <YAxis width={49} tickFormatter={(value: number) => duration(Math.round(value))}
                tick={{ fill: 'var(--muted)', fontSize: 11 }} axisLine={false} tickLine={false} />
              <Tooltip labelFormatter={(label) => typeof label === 'string' ? calendarDay(label, 'long') : ''} contentStyle={tooltipStyle}
                formatter={(value) => typeof value === 'number' ? duration(value) : '—'} />
              <Bar dataKey="active_seconds" name="Study time" fill="var(--link)" fillOpacity={.72} radius={[3, 3, 0, 0]}
                isAnimationActive={false} maxBarSize={17} />
            </BarChart>
          </ResponsiveContainer>
        </div> : <div className="learning-chart-empty"><Clock3 size={28} strokeWidth={1.5} /><span>Active study time will appear here as you use the workspace.</span></div>}
      </section>
    </div>
    {(data.attempt_count > 0 || data.active_seconds > 0) && <details className="learning-panel learning-daily">
      <summary>View daily totals</summary>
      <div className="table-scroll"><table>
        <thead><tr><th scope="col">Day</th><th scope="col">Study time</th><th scope="col">Attempts</th><th scope="col">Score</th></tr></thead>
        <tbody>{data.points.slice().reverse().map((point) => <tr key={point.day}><th scope="row">{calendarDay(point.day)}</th>
          <td>{duration(point.active_seconds)}</td><td>{point.attempts}</td><td>{percentage(point.average_score)}</td></tr>)}</tbody>
      </table></div>
    </details>}
  </>
}
