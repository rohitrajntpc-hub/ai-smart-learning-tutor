import './quizzes.css'
import { useEffect, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, ArrowRight, ClipboardList, LoaderCircle } from 'lucide-react'
import { Link, useLocation, useSearchParams } from 'react-router-dom'
import { errorMessage } from '../../api/client'
import { useSession } from '../auth/session'
import { getQuiz, quizLibrary, quizTitle, typeLabels, type PracticePreset, type Quiz, type QuizResult } from './api'
import { QuizGenerator } from './generator'
import { QuizReview } from './review'
import { DailyPractice } from './daily-practice'
import { QuizRunner } from './runner'

export default function QuizPractice() {
  const { user } = useSession()
  const owner = user?.id ?? ''
  const cache = useQueryClient()
  const [params, setParams] = useSearchParams()
  const location = useLocation()
  const preset = (location.state as { practice?: PracticePreset } | null)?.practice
  const quizId = params.get('id')
  const results = params.get('attempt')
  const mounted = useRef(false)
  const activeView = useRef({ quizId, results })
  activeView.current = { quizId, results }

  useEffect(() => {
    mounted.current = true
    return () => { mounted.current = false }
  }, [])

  function created(quiz: Quiz) {
    if (!mounted.current || activeView.current.quizId !== null) return
    cache.setQueryData(['quizzes', owner, 'quiz', quiz.id], quiz)
    void cache.invalidateQueries({ queryKey: ['quizzes', owner, 'library'] })
    setParams({ id: quiz.id })
  }

  function submitted(result: QuizResult) {
    if (!mounted.current || !quizId || activeView.current.quizId !== quizId || activeView.current.results) return
    void cache.invalidateQueries({ queryKey: ['quizzes', owner] })
    setParams({ id: quizId, attempt: result.attempt.id })
  }

  const quiz = useQuery({
    queryKey: ['quizzes', owner, 'quiz', quizId],
    queryFn: () => getQuiz(quizId!), enabled: !!quizId, retry: false,
  })

  if (!quizId) return <section className="quiz-area">
    <header className="quiz-overview-heading"><h1>Quiz practice</h1><p className="subdued">Check what you remember and review what you missed.</p></header>
    {params.has('review') ? <>
      <Link className="back-link quiz-back" to="/app/quizzes"><ArrowLeft size={17} />All quizzes</Link>
      <DailyPractice owner={owner} />
    </> : <div className="quiz-home-layout">
      <QuizGenerator key={location.key} preselect={params.get('source')} practice={preset}
        owner={owner} language={user?.language ?? 'en'} onCreated={created} />
      <div className="quiz-review-body">
        <Link className="button quiet" to="/app/quizzes?review=1">Daily review <ArrowRight size={17} /></Link>
        <QuizLibrary owner={owner} onOpen={(id, showResults) => setParams(showResults ? { id, attempt: 'latest' } : { id })} />
      </div>
    </div>}
  </section>

  return <div className="quiz-area">
    <button className="back-link quiz-back" onClick={() => setParams({})}><ArrowLeft size={17} />All quizzes</button>
    {quiz.isPending && <div className="quiz-empty" role="status"><LoaderCircle className="spinner" size={21} /> Loading quiz…</div>}
    {quiz.isError && <div className="notice warning" role="alert">{errorMessage(quiz.error)}
      <button className="text-link" onClick={() => void quiz.refetch()}>Try again</button></div>}
    {quiz.data && (results ? <QuizReview key={quizId} owner={owner} quiz={quiz.data} attemptId={results === 'latest' ? undefined : results}
      onRetake={() => setParams({ id: quizId })} onAttempt={(id) => setParams({ id: quizId, attempt: id })} />
      : <QuizRunner key={quizId} owner={owner} quiz={quiz.data} onSubmitted={submitted}
        onHistory={() => setParams({ id: quizId, attempt: 'latest' })} />)}
  </div>
}

function QuizLibrary({ owner, onOpen }: { owner: string; onOpen: (id: string, results: boolean) => void }) {
  const [page, setPage] = useState(1)
  const library = useQuery({ queryKey: ['quizzes', owner, 'library', page], queryFn: () => quizLibrary(page), retry: false })
  return <section className="quiz-panel quiz-library" aria-labelledby="quiz-library-title">
    <header><h2 id="quiz-library-title">Saved quizzes</h2><p className="subdued">Take a quiz again or compare past attempts.</p></header>
    {library.isPending && <div className="quiz-empty" role="status"><LoaderCircle className="spinner" size={20} /> Loading quizzes…</div>}
    {library.isError && <div className="notice warning quiz-notice" role="alert">{errorMessage(library.error)}
      <button className="text-link" onClick={() => void library.refetch()}>Try again</button></div>}
    {library.data?.items.length === 0 && <div className="quiz-empty">
      <ClipboardList size={30} strokeWidth={1.6} /><strong>No quizzes yet</strong><p>Generated quizzes appear here.</p>
    </div>}
    {!!library.data?.items.length && <ul className="quiz-library-list">
      {library.data.items.map((quiz) => <li key={quiz.id}>
        <h3>{quizTitle(quiz)}</h3>
        <p>{quiz.question_count} {quiz.question_count === 1 ? 'question' : 'questions'} · {typeLabels[quiz.question_type]}</p>
        <small>{quiz.source_filename}</small>
        <div>
          <button className="text-link" onClick={() => onOpen(quiz.id, false)} aria-label={'Start quiz: ' + quizTitle(quiz)}>
            Start quiz <ArrowRight size={15} />
          </button>
          {quiz.attempt_count > 0 && <button className="text-link" onClick={() => onOpen(quiz.id, true)}
            aria-label={'View results: ' + quizTitle(quiz)}>{quiz.attempt_count} {quiz.attempt_count === 1 ? 'attempt' : 'attempts'}</button>}
        </div>
      </li>)}
    </ul>}
    {(page > 1 || library.data?.has_more) && <div className="quiz-page-nav">
      <button className="icon-button" aria-label="Previous quizzes" disabled={page === 1} onClick={() => setPage(page - 1)}><ArrowLeft size={17} /></button>
      <span>Page {page}</span>
      <button className="icon-button" aria-label="More quizzes" disabled={!library.data?.has_more} onClick={() => setPage(page + 1)}><ArrowRight size={17} /></button>
    </div>}
  </section>
}
