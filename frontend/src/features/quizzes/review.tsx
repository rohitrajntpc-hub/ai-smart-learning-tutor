import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, ArrowRight, CheckCircle2, CircleMinus, FileText, ListChecks, LoaderCircle, RotateCcw, XCircle } from 'lucide-react'
import { Link } from 'react-router-dom'
import { citationHref, citationLabel } from '../tutor/source'
import { errorMessage } from '../../api/client'
import { displayAnswer, getResults, quizTitle, scorePercent, type Attempt, type Quiz } from './api'

const submittedFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })

export function QuizReview({ owner, quiz, attemptId, onRetake, onAttempt }: {
  owner: string; quiz: Quiz; attemptId?: string; onRetake: () => void; onAttempt: (id: string) => void
}) {
  const [page, setPage] = useState(1)
  const [wrongOnly, setWrongOnly] = useState(false)
  const response = useQuery({
    queryKey: ['quizzes', owner, 'results', quiz.id, attemptId, page],
    queryFn: () => getResults(quiz.id, attemptId, page), retry: false,
  })
  const result = response.data?.result
  const score = result ? scorePercent(result.attempt) : 0
  const reviewed = result?.answers.filter((answer) => !wrongOnly || !answer.is_correct) ?? []

  function attemptLabel(attempt: Attempt) {
    return submittedFormat.format(new Date(attempt.submitted_at))
  }

  return <section className="quiz-review">
    <header className="quiz-session-heading"><div><h1>{quizTitle(quiz)}</h1><p className="subdued">Quiz results</p></div>
      <button className="button quiet" onClick={onRetake}><RotateCcw size={17} />{result ? 'Retake quiz' : 'Start quiz'}</button>
    </header>
    {response.isPending && <div className="quiz-empty" role="status"><LoaderCircle className="spinner" size={20} /> Loading results…</div>}
    {response.isError && <div className="notice warning" role="alert">{errorMessage(response.error)}
      <button className="text-link" onClick={() => void response.refetch()}>Try again</button></div>}
    {response.data && !result && <div className="quiz-panel quiz-empty">
      <ListChecks size={30} /><strong>No submitted attempts</strong><p>Submit a quiz to review your score and answers.</p>
    </div>}
    {result && <div className="quiz-session-layout quiz-review-layout">
      <div className="quiz-review-body">
        <div className="quiz-score">
          <span className="quiz-score-value">{score}%</span>
          <div><strong>{result.attempt.correct_count} of {result.attempt.total_questions} correct</strong>
            <p>Submitted {attemptLabel(result.attempt)}</p>
            <progress value={result.attempt.correct_count} max={result.attempt.total_questions} aria-label="Quiz score" />
          </div>
        </div>
        <div className="quiz-review-heading"><h2>Answer review</h2>
          <button className="button quiet" type="button" aria-pressed={wrongOnly} onClick={() => setWrongOnly(!wrongOnly)}>
            {wrongOnly ? 'Show all answers' : 'Review mistakes'}
          </button>
        </div>
        {!reviewed.length && <div className="quiz-panel quiz-empty" role="status">Every answer was correct.</div>}
        {reviewed.map((answer) => {
          const Icon = answer.is_correct ? CheckCircle2 : answer.submitted_answer === null ? CircleMinus : XCircle
          const citation = answer.citation
          return <article className="quiz-panel quiz-answer-review" key={answer.question.id}>
            <div className="quiz-review-state"><span>Question {answer.question.position}</span>
              <span className={'review-status ' + (answer.is_correct ? 'correct' : 'incorrect')}><Icon size={15} />
                {answer.is_correct ? 'Correct' : answer.submitted_answer === null ? 'Skipped' : 'Incorrect'}</span>
            </div>
            <h3>{answer.question.text}</h3>
            <dl className="quiz-answer-values">
              <div><dt>Your answer</dt><dd>{displayAnswer(answer, answer.submitted_answer)}</dd></div>
              <div><dt>Correct answer</dt><dd>{displayAnswer(answer, answer.correct_answer)}</dd></div>
            </dl>
            <p>{answer.explanation}</p>
            {answer.feedback && <p className="quiz-feedback"><strong>Feedback</strong> {answer.feedback}</p>}
            {citation && <Link className="quiz-citation" to={citationHref(citation)}><FileText size={15} /><span>{citationLabel(citation)}</span></Link>}
          </article>
        })}
      </div>
      <aside className="quiz-panel quiz-attempt-list" aria-label="Attempt history">
        <h2>Attempts</h2>
        <ul>{response.data?.attempts.map((attempt) => (
          <li key={attempt.id}><button type="button" aria-current={attempt.id === result.attempt.id ? 'true' : undefined}
            onClick={() => onAttempt(attempt.id)}>
            <span>{attemptLabel(attempt)}</span><strong>{scorePercent(attempt)}%</strong>
          </button></li>
        ))}</ul>
        {(page > 1 || response.data?.has_more) && <div className="quiz-page-nav">
          <button className="icon-button" aria-label="Previous attempts" disabled={page === 1} onClick={() => setPage(page - 1)}><ArrowLeft size={17} /></button>
          <span>Page {page}</span>
          <button className="icon-button" aria-label="More attempts" disabled={!response.data?.has_more} onClick={() => setPage(page + 1)}><ArrowRight size={17} /></button>
        </div>}
      </aside>
    </div>}
  </section>
}
