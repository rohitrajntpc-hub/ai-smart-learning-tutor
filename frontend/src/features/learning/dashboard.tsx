import './learning.css'
import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ArrowRight, BarChart3, BookOpen, CheckSquare2, Clock3, FileText, Flame, LoaderCircle, Sparkles, Target, Video, type LucideIcon } from 'lucide-react'
import { Link } from 'react-router-dom'
import { errorMessage } from '../../api/client'
import { useSession } from '../auth/session'
import { dashboardKey, loadDashboard, type ActivityEvent, type Metric, type Recommendation, type Topic } from './api'
import { DailyReviewPreview } from '../quizzes/daily-practice'
import { clearResume, latestResume, resumePath } from './resume'
import { timestamp } from '../tutor/source'
import { activityPath, calendarDay, duration, eventTime, percentage } from './presentation'

const activityKind = {
  document: { label: 'PDF uploaded', icon: FileText },
  video: { label: 'Video added', icon: Video },
  quiz: { label: 'Quiz submitted', icon: CheckSquare2 },
  tutor: { label: 'Tutor conversation', icon: Sparkles },
}

export default function LearningDashboard() {
  const { user } = useSession()
  const query = useQuery({ queryKey: dashboardKey(user?.id ?? ''), queryFn: loadDashboard, retry: false })
  const data = query.data
  const name = user?.name.split(' ')[0] || 'there'
  return <section className="learning-overview">
    <header className="learning-hero">
      <div>
        {data && <p className="learning-date">{calendarDay(data.date, 'long')}</p>}
        <h1>Welcome, {name}.</h1>
        <p>Keep track of your study time, quiz results, and what to practice next.</p>
      </div>
      <div className="learning-hero-actions">
        <Link className="text-link" to="/app/settings">Set your study preferences</Link>
        <Link className="button learning-hero-link" to="/app/analytics"><BarChart3 size={18} />Learning analytics</Link>
      </div>
    </header>
    <ContinueStudying key={user?.id} owner={user?.id} />
    {query.isPending && <div className="learning-fallback" role="status"><LoaderCircle size={21} className="spinner" />Loading your overview…</div>}
    {query.isError && <div className="notice warning learning-error" role="alert">{errorMessage(query.error)}
      <button type="button" className="text-link" onClick={() => void query.refetch()}>Try again</button></div>}
    {data && <>
      <MetricCards metrics={data.metrics} />
      <DailyReviewPreview owner={user?.id ?? ''} />
      <div className="learning-overview-grid">
        <NextActivity recommendation={data.recommendation} />
        <RecentActivity events={data.recent_activity} />
      </div>
      <section className="learning-panel learning-recent learning-upcoming" aria-labelledby="upcoming-study">
        <header><h2 id="upcoming-study">Upcoming study tasks</h2>
          <Link className="text-link" to="/app/roadmap">Open roadmap <ArrowRight size={15} /></Link></header>
        {data.upcoming_tasks.length ? <ul>{data.upcoming_tasks.map((task) => <li key={task.id}>
          <Link to={'/app/roadmap?' + new URLSearchParams({ id: task.plan_id })}>
            <span className="learning-event-content"><strong>{task.title}</strong>
              <small>{calendarDay(task.due_date)} · {task.duration_minutes} min</small>
            </span><ArrowRight size={15} />
          </Link>
        </li>)}</ul> : <p className="learning-empty">Create a roadmap to schedule your next study session.</p>}
      </section>
      <PriorityTopics items={data.weak_topics} />
    </>}
  </section>
}

function ContinueStudying({ owner }: { owner?: string }) {
  const [item, setItem] = useState(() => latestResume(owner))
  if (!item) return null
  const position = item.kind === 'document' ? 'Page ' + item.position
    : item.kind === 'video' ? timestamp(item.position) : 'Question ' + item.position
  return <section className="learning-panel learning-resume" aria-labelledby="continue-studying">
    <div><h2 id="continue-studying">Continue studying</h2><p>{item.title} · {position}</p></div>
    <div>
      <button className="text-link" type="button" onClick={() => {
        clearResume(owner, item.kind, item.id)
        setItem(latestResume(owner))
      }}>Dismiss</button>
      <Link className="button primary" to={resumePath(item)}>Resume <ArrowRight size={16} /></Link>
    </div>
  </section>
}

function MetricCards({ metrics }: { metrics: Metric }) {
  const entries: { label: string; value: string; icon: LucideIcon; description: string; style?: string }[] = [
    { label: 'Active study time', value: duration(metrics.active_seconds), icon: Clock3, description: 'Across your study tools' },
    { label: 'Documents uploaded', value: String(metrics.documents_uploaded), icon: FileText, description: 'In your library' },
    { label: 'Quizzes completed', value: String(metrics.quizzes_completed), icon: CheckSquare2,
      description: metrics.quiz_attempts + (metrics.quiz_attempts === 1 ? ' submitted attempt' : ' submitted attempts') },
    { label: 'Average quiz score', value: percentage(metrics.average_quiz_score), icon: Target,
      description: metrics.average_quiz_score === null ? 'Submit a quiz to see a score' : 'Across submitted attempts' },
    { label: 'Study streak', value: metrics.streak_days + (metrics.streak_days === 1 ? ' day' : ' days'), icon: Flame,
      description: 'Consecutive study days', style: 'streak-color' },
  ]
  return <dl className="learning-metrics">
    {entries.map(({ label, value, icon: Icon, description, style }) => <div className="learning-metric" key={label}>
      <dt><span>{label}</span><span className={'metric-icon ' + (style ?? '')}><Icon size={18} aria-hidden="true" /></span></dt>
      <dd><span>{value}</span><small>{description}</small></dd>
    </div>)}
  </dl>
}

function NextActivity({ recommendation }: { recommendation: Recommendation }) {
  const { kind, quiz_id: quizId, attempt_id: attemptId, document_id: documentId } = recommendation
  let heading = 'Add a study PDF'
  let description = 'Upload study material to start building your learning history.'
  let path = '/app/documents'
  let action = 'Open My Documents'
  if (kind === 'review_topic' || kind === 'review_attempt') {
    heading = 'Review ' + (recommendation.topic || 'your quiz')
    description = kind === 'review_topic'
      ? percentage(recommendation.accuracy) + ' accuracy across ' + recommendation.answered_count + ' answered questions. Review the explanations and try the topic again.'
      : 'Revisit the explanations and source pages from your latest attempt.'
    path = '/app/quizzes?' + new URLSearchParams({ id: quizId ?? '', attempt: attemptId ?? 'latest' })
    action = 'Review attempt'
  } else if (kind === 'practice_pdf' || kind === 'practice_video') {
    heading = kind === 'practice_pdf' ? 'Practice with your PDF' : 'Practice with your lecture'
    description = 'Create a short quiz from your study material to see what you remember.'
    path = '/app/quizzes?' + new URLSearchParams({ source: documentId ?? '' })
    action = 'Create a quiz'
  } else if (kind === 'review_cards') {
    heading = 'Review due flashcards'
    description = recommendation.due_cards + (recommendation.due_cards === 1 ? ' card is ready for review.' : ' cards are ready for review.')
    path = '/app/flashcards'
    action = 'Review flashcards'
  }
  const sourcePath = recommendation.source_type === 'pdf' ? '/app/documents?' : '/app/videos?'
  return <section className="learning-panel learning-next" aria-labelledby="next-learning">
    <header><div className="learning-panel-icon"><BookOpen size={20} /></div><h2 id="next-learning">Next activity</h2></header>
    <h3>{heading}</h3>
    <p>{description}</p>
    <div className="learning-next-actions">
      <Link to={path} className="button primary">{action}<ArrowRight size={17} /></Link>
      {documentId && <Link className="text-link" to={sourcePath + new URLSearchParams({ id: documentId })}>{recommendation.source_type === 'pdf' ? 'Open source PDF' : 'Open source video'}</Link>}
    </div>
  </section>
}

function RecentActivity({ events }: { events: ActivityEvent[] }) {
  return <section className="learning-panel learning-recent" aria-labelledby="recent-learning">
    <header><h2 id="recent-learning">Recent activity</h2></header>
    {events.length ? <ul>
      {events.map((event) => {
        const { label, icon: Icon } = activityKind[event.kind]
        return <li key={event.kind + (event.attempt_id ?? event.id)}><Link to={activityPath(event)}>
          <span className="learning-event-icon"><Icon size={17} aria-hidden="true" /></span>
          <span className="learning-event-content"><strong>{event.title}</strong>
            <small>{label} · <time dateTime={event.occurred_at}>{eventTime(event.occurred_at)}</time></small>
          </span>
          {event.score !== null && <span className="learning-event-score">{percentage(event.score)}</span>}
        </Link></li>
      })}
    </ul> : <p className="learning-empty">Your uploads, quiz attempts, and tutor conversations will appear here.</p>}
  </section>
}

function PriorityTopics({ items }: { items: Topic[] }) {
  return <section className="learning-panel learning-priorities" aria-labelledby="review-learning">
    <header><h2 id="review-learning">Topics to review</h2>
      {items.length > 0 && <Link className="text-link" to="/app/analytics?topics=weak">See all <ArrowRight size={15} /></Link>}
    </header>
    {items.length ? <ul>
      {items.map((item) => <li key={item.id}>
        <div><strong>{item.topic}</strong><small>{item.subject} · {item.evidence_answered_count} answered</small></div>
        <progress max={100} value={item.evidence_accuracy ?? 0} aria-label={item.topic + ' accuracy'} />
        <strong className="learning-review-score">{percentage(item.evidence_accuracy)}</strong>
      </li>)}
    </ul> : <p className="learning-empty">Topic recommendations appear when quiz attempts provide enough evidence.</p>}
  </section>
}
