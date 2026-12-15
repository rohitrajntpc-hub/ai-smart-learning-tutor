import { useQuery } from '@tanstack/react-query'
import { ArrowRight, BookOpen, RotateCcw } from 'lucide-react'
import { Link } from 'react-router-dom'
import { errorMessage } from '../../api/client'
import { citationHref, citationLabel } from '../tutor/source'
import { dailyReviewKey, displayAnswer, loadDailyReview } from './api'

function useDailyReview(owner: string) {
  return useQuery({ queryKey: dailyReviewKey(owner), queryFn: loadDailyReview, enabled: !!owner, retry: false })
}

export function DailyReviewPreview({ owner }: { owner: string }) {
  const { data } = useDailyReview(owner)
  if (!data?.items.length) return null
  const count = data.items.length
  return <section className="learning-panel learning-resume" aria-labelledby="daily-review-preview">
    <div><h2 id="daily-review-preview">Daily review</h2>
      <p>{count} {count === 1 ? 'question' : 'questions'} to revisit from your quiz attempts.</p></div>
    <Link className="button primary" to="/app/quizzes?review=1">Start review <ArrowRight size={16} /></Link>
  </section>
}

export function DailyPractice({ owner }: { owner: string }) {
  const query = useDailyReview(owner)
  const items = query.data?.items ?? []
  return <section className="quiz-review-body" aria-labelledby="daily-practice-title">
    <header className="quiz-panel"><h2 id="daily-practice-title">Daily review</h2>
      <p className="subdued">Recall each answer before revealing it. Answer correctly on a retake to clear it from your review.</p>
    </header>
    {query.isPending && <p role="status">Loading your review...</p>}
    {query.isError && <div className="notice warning" role="alert">{errorMessage(query.error)}
      <button type="button" className="text-link" onClick={() => void query.refetch()}>Try again</button></div>}
    {query.isSuccess && !items.length && <p className="quiz-panel">You're caught up. Missed or skipped quiz questions will appear here.</p>}
    {items.map(({ quiz_id: quizId, subject, topic, answer }) => <article className="quiz-panel quiz-answer-review" key={answer.question.id}>
      <div className="quiz-review-state"><span>{topic || subject}</span>
        <span className="review-status incorrect">{answer.submitted_answer === null ? 'Skipped' : 'Missed'}</span></div>
      <h3>{answer.question.text}</h3>
      <details>
        <summary>Reveal answer</summary>
        <p><strong>{displayAnswer(answer, answer.correct_answer)}</strong></p>
        <p>{answer.explanation}</p>
        {answer.feedback && <p className="quiz-feedback">{answer.feedback}</p>}
      </details>
      <div className="daily-practice-actions">
        <Link className="text-link" to={'/app/quizzes?' + new URLSearchParams({ id: quizId })}>
          <RotateCcw size={15} />Retake quiz
        </Link>
        {answer.citation && <>
          <Link className="quiz-citation" to={citationHref(answer.citation)}>{citationLabel(answer.citation)}</Link>
          <Link className="text-link" to={'/app/flashcards?' + new URLSearchParams({ source: answer.citation.document_id })}>
            <BookOpen size={15} />Make flashcards
          </Link>
        </>}
      </div>
    </article>)}
    {query.data?.has_more && <p className="subdued">More questions will appear as you clear these.</p>}
  </section>
}
