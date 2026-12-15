import { useRef, useState } from 'react'
import { ArrowLeft, ArrowRight, Check, FileText, LoaderCircle } from 'lucide-react'
import { clearResume, saveResume } from '../learning/resume'
import { errorMessage } from '../../api/client'
import { difficultyLabels, quizTitle, submitQuiz, typeLabels, type Quiz, type QuizResult } from './api'

type Draft = {
  answers: Record<string, string>
  index: number
  request?: { submissionId: string; signature: string }
}

function readDraft(key: string, quiz: Quiz): Draft {
  try {
    const saved = JSON.parse(sessionStorage.getItem(key) ?? localStorage.getItem(key) ?? 'null') as Draft | null
    if (saved && Number.isInteger(saved.index) && saved.answers && typeof saved.answers === 'object') {
      const answers = Object.fromEntries(quiz.questions
        .filter((question) => typeof saved.answers[question.id] === 'string')
        .map((question) => [question.id, saved.answers[question.id]]))
      return { answers, index: Math.min(Math.max(saved.index, 0), quiz.questions.length - 1), request: saved.request }
    }
  } catch {
    // A blocked or unavailable session store still allows an in-memory attempt.
  }
  return { answers: {}, index: 0 }
}

function putDraft(key: string, draft: Draft) {
  try {
    const value = JSON.stringify(draft)
    sessionStorage.setItem(key, value)
    localStorage.setItem(key, value)
  } catch {
    // Continue with the current in-memory attempt.
  }
}

export function QuizRunner({ quiz, owner, onSubmitted, onHistory }: {
  quiz: Quiz; owner: string; onSubmitted: (result: QuizResult) => void; onHistory: () => void
}) {
  const key = 'tutor-quiz-draft:' + owner + ':' + quiz.id
  const [draft, setDraft] = useState<Draft>(() => readDraft(key, quiz))
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const confirm = useRef<HTMLDialogElement>(null)
  const heading = useRef<HTMLHeadingElement>(null)
  const question = quiz.questions[draft.index]
  const answered = quiz.questions.filter((item) => draft.answers[item.id]?.trim()).length
  const remaining = quiz.questions.length - answered

  function update(next: Draft) {
    setDraft(next)
    putDraft(key, next)
    saveResume(owner, { kind: 'quiz', id: quiz.id, title: quizTitle(quiz), position: next.index + 1 })
  }

  function navigate(index: number) {
    update({ ...draft, index })
    requestAnimationFrame(() => heading.current?.focus())
  }

  async function submit() {
    if (submitting) return
    setSubmitting(true)
    setError('')
    const answers = Object.fromEntries(Object.entries(draft.answers)
      .map(([id, value]) => [id, value.trim()])
      .filter(([, value]) => value.length)
      .sort(([left], [right]) => left.localeCompare(right)))
    const signature = JSON.stringify(answers)
    const request = draft.request?.signature === signature ? draft.request : { submissionId: crypto.randomUUID(), signature }
    update({ ...draft, request })
    try {
      const result = await submitQuiz(quiz.id, request.submissionId, answers)
      try { sessionStorage.removeItem(key); localStorage.removeItem(key) } catch { /* Browser storage is optional. */ }
      clearResume(owner, 'quiz', quiz.id)
      confirm.current?.close()
      onSubmitted(result)
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setSubmitting(false)
    }
  }

  return <section className="quiz-session">
    <header className="quiz-session-heading">
      <div><h1>{quizTitle(quiz)}</h1><p className="subdued">{typeLabels[quiz.question_type]} · {difficultyLabels[quiz.difficulty]}</p></div>
      {quiz.attempt_count > 0 && <button className="button quiet" disabled={submitting} onClick={onHistory}>View past results</button>}
    </header>
    <div className="quiz-session-layout">
      <article className="quiz-panel quiz-question" aria-labelledby="current-question">
        <span className="quiz-question-position">Question {question.position} of {quiz.question_count}</span>
        <h2 tabIndex={-1} ref={heading} id="current-question">{question.text}</h2>
        {question.options.length ? <fieldset className="quiz-choice-list" disabled={submitting} aria-labelledby="current-question">
          {question.options.map((option) => (
            <label key={option.id} className={draft.answers[question.id] === option.id ? 'selected' : ''}>
              <input type="radio" name={'answer-' + question.id} value={option.id} checked={draft.answers[question.id] === option.id}
                onChange={() => update({ ...draft, answers: { ...draft.answers, [question.id]: option.id } })} />
              {quiz.question_type === 'mcq' && <span className="quiz-option-key" aria-hidden="true">{option.id}</span>}
              <span>{option.text}</span>
            </label>
          ))}
        </fieldset> : <div className="quiz-written">
          <label htmlFor="quiz-written-answer">Your answer</label>
          <textarea id="quiz-written-answer" rows={4} maxLength={1200} disabled={submitting}
            placeholder={quiz.language === 'hi' ? 'अपना उत्तर लिखें…' : 'Write your answer in your own words…'}
            value={draft.answers[question.id] ?? ''}
            onChange={(event) => update({ ...draft, answers: { ...draft.answers, [question.id]: event.target.value } })} />
        </div>}
        <div className="quiz-question-actions">
          <button className="button quiet" disabled={!draft.index || submitting} onClick={() => navigate(draft.index - 1)}>
            <ArrowLeft size={17} />Previous
          </button>
          {draft.index < quiz.questions.length - 1
            ? <button className="button primary" disabled={submitting} onClick={() => navigate(draft.index + 1)}>Next <ArrowRight size={17} /></button>
            : <button className="button primary" disabled={submitting} onClick={() => { setError(''); confirm.current?.showModal() }}>Review &amp; submit</button>}
        </div>
      </article>
      <aside className="quiz-panel quiz-navigator" aria-label="Question navigator">
        <h2>Your progress</h2>
        <div className="quiz-progress-caption"><span>{answered} of {quiz.question_count} answered</span>
          <strong>{Math.round(100 * answered / quiz.question_count)}%</strong></div>
        <progress aria-label="Quiz completion" value={answered} max={quiz.question_count} />
        <div className="quiz-question-grid">
          {quiz.questions.map((item, index) => {
            const complete = !!draft.answers[item.id]?.trim()
            return <button key={item.id} type="button" aria-current={index === draft.index ? 'step' : undefined}
              className={complete ? 'answered' : ''} aria-label={'Go to question ' + item.position + (complete ? ', answered' : ', unanswered')}
              onClick={() => navigate(index)} disabled={submitting}>
              {item.position}{complete && <Check size={11} aria-hidden="true" />}
            </button>
          })}
        </div>
        <div className="quiz-source-line"><FileText size={17} /><span>{quiz.source_filename}</span></div>
        <button className="button quiet" disabled={submitting} onClick={() => { setError(''); confirm.current?.showModal() }}>Submit quiz</button>
      </aside>
    </div>
    <dialog className="quiz-dialog" ref={confirm} aria-labelledby="submit-title"
      onCancel={(event) => { if (submitting) event.preventDefault() }}>
      <h2 id="submit-title">Submit this attempt?</h2>
      <p>{remaining ? remaining + (remaining === 1 ? ' question is unanswered. ' : ' questions are unanswered. ')
        : 'You’ve answered every question. '}Your results will show the correct answers and explanations.</p>
      {error && <div className="notice warning" role="alert">{error}</div>}
      <div className="quiz-dialog-actions">
        <button className="button quiet" disabled={submitting} onClick={() => confirm.current?.close()}>Keep working</button>
        <button className="button primary" disabled={submitting} onClick={() => void submit()}>
          {submitting ? <><LoaderCircle size={17} className="spinner" />Scoring…</> : 'Submit answers'}
        </button>
      </div>
    </dialog>
  </section>
}
