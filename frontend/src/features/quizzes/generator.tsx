import { useEffect, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ArrowRight, BookOpen, CheckSquare2, FileText, LoaderCircle, PenLine } from 'lucide-react'
import { Link } from 'react-router-dom'
import { errorMessage } from '../../api/client'
import { listSources, loadSource, tutorStatus, type Source } from '../tutor/api'
import { citationLabel } from '../tutor/source'
import { difficultyLabels, type PracticePreset, generateQuiz, typeLabels, type Difficulty, type Language, type QuestionType, type Quiz } from './api'

const typeIcons = { mcq: CheckSquare2, true_false: BookOpen, short_answer: PenLine }

function canUse(source: Source) {
  return source.index_status !== 'extracting' && source.index_status !== 'failed'
}

export function QuizGenerator({ owner, language: initialLanguage, onCreated, preselect, practice }: {
  owner: string; preselect?: string | null; practice?: PracticePreset; language: Language; onCreated: (quiz: Quiz) => void
}) {
  const [source, setSource] = useState<Source | null>(null)
  const [sourceTouched, touchSource] = useState(false)
  const [search, setSearch] = useState('')
  const [filter, setFilter] = useState('')
  const [sourcePage, setSourcePage] = useState(1)
  const [subject, setSubject] = useState(practice?.source.filename.replace(/\.pdf$/i, '').slice(0, 80).trim() || '')
  const [topic, setTopic] = useState(practice?.question.replace(/\s+/g, ' ').trim().slice(0, 120) ?? '')
  const [count, setCount] = useState(practice ? '3' : '5')
  const [pinCitation, setPinCitation] = useState(true)
  const [difficulty, setDifficulty] = useState<Difficulty>('beginner')
  const [type, setType] = useState<QuestionType>('mcq')
  const [language, setLanguage] = useState(initialLanguage)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const status = useQuery({ queryKey: ['tutor', owner, 'status'], queryFn: tutorStatus, retry: false })
  const sources = useQuery({
    queryKey: ['tutor', owner, 'sources', sourcePage, filter],
    queryFn: () => listSources(sourcePage, filter), retry: false,
    refetchInterval: (result) => result.state.data?.items.some((item) =>
      ['extracting', 'indexing', 'queued'].includes(item.index_status)) ? 1800 : false,
  })
  useEffect(() => {
    const timer = window.setTimeout(() => {
      setFilter(search.trim())
      setSourcePage(1)
    }, 220)
    return () => window.clearTimeout(timer)
  }, [search])

  const preset = useQuery({ queryKey: ['tutor', owner, 'source', preselect], enabled: !!preselect && !sourceTouched,
    queryFn: () => loadSource(preselect!), refetchInterval: (entry) => entry.state.data?.index_status === 'extracting' ? 1700 : false })
  const preferred = sourceTouched ? source : preset.data ?? source
  const latestSource = sources.data?.items.find((item) => item.id === preferred?.id) ?? preferred
  const options = sources.data?.items ?? []
  const visible = latestSource && !options.some((item) => item.id === latestSource.id) ? [latestSource, ...options] : options
  const citation = pinCitation && latestSource?.id === practice?.source.document_id ? practice?.source : undefined
  const validCount = Number.isInteger(Number(count)) && Number(count) >= 1 && Number(count) <= 15
  const canGenerate = !busy && !!status.data?.tutor_available && !!latestSource && canUse(latestSource)
    && !!subject.trim() && validCount

  async function create() {
    if (!latestSource || !canGenerate) return
    setBusy(true)
    setError('')
    try {
      onCreated(await generateQuiz({
        document_id: latestSource.id, subject: subject.trim(), topic: topic.trim() || null,
        count: Number(count), difficulty, question_type: type, language,
        source_page: citation?.page_number, source_start: citation?.start_seconds ?? undefined,
      }))
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setBusy(false)
    }
  }

  return <section className="quiz-panel quiz-generator" aria-labelledby="generator-title">
    <header><h2 id="generator-title">Create a quiz</h2><p className="subdued">Turn one of your study sources into a practice session.</p></header>
    {status.data && !status.data.tutor_available && <div className="notice quiz-notice" role="status">
      Set up the AI provider in the project <code>.env</code> to generate a quiz.
    </div>}
    {status.isError && <div className="notice warning quiz-notice" role="alert">
      {errorMessage(status.error)} <button className="text-link" onClick={() => void status.refetch()}>Check connection</button>
    </div>}
    <form className="quiz-create-form" onSubmit={(event) => { event.preventDefault(); void create() }}>
      <fieldset disabled={busy}>
        {citation && <div className="notice quiz-notice">
          <span>Practice from {citationLabel(citation)}</span>
          <button type="button" className="text-link" onClick={() => setPinCitation(false)}>Use topic search</button>
        </div>}
        <div className="quiz-source-field">
          <label htmlFor="quiz-source">Study source</label>
          <div className="quiz-source-search"><FileText size={17} /><input aria-label="Find a source PDF" placeholder="Filter by filename"
            value={search} maxLength={120} onChange={(event) => setSearch(event.target.value)} /></div>
          <select id="quiz-source" value={latestSource?.id ?? ''} required onChange={(event) => {
            touchSource(true); setSource(visible.find((item) => item.id === event.target.value) ?? null)
          }}>
            <option value="">Choose study material</option>
            {visible.map((item) => <option key={item.id} value={item.id} disabled={!canUse(item)}>
              {item.filename}{canUse(item) ? '' : ' · ' + (item.index_status === 'failed' ? 'Extraction failed' : 'Processing')}
            </option>)}
          </select>
          {preset.isError && !sourceTouched && <small className="field-error" role="alert">
            {errorMessage(preset.error)} Choose another study source.</small>}
          {sources.isPending && <small role="status">Loading PDFs…</small>}
          {sources.isError && <small className="field-error" role="alert">{errorMessage(sources.error)}
            <button className="text-link" type="button" onClick={() => void sources.refetch()}>Retry</button></small>}
          {options.length === 0 && sources.isSuccess && <small>{filter ? 'No matching study sources.' : <Link to="/app/documents">Upload a PDF in My Documents</Link>}</small>}
          {(sourcePage > 1 || sources.data?.has_more) && <div className="quiz-source-pagination">
            <button className="text-link" type="button" disabled={sourcePage === 1} onClick={() => setSourcePage(sourcePage - 1)}>Previous PDFs</button>
            <button className="text-link" type="button" disabled={!sources.data?.has_more} onClick={() => setSourcePage(sourcePage + 1)}>More PDFs</button>
          </div>}
        </div>
        <div className="quiz-form-grid">
          <div><label htmlFor="quiz-subject">Subject</label><input id="quiz-subject" value={subject} maxLength={80}
            placeholder="e.g. Biology" required onChange={(event) => setSubject(event.target.value)} /></div>
          <div><label htmlFor="quiz-topic">Topic <small>optional</small></label><input id="quiz-topic" value={topic} maxLength={120}
            placeholder="e.g. Cell membranes" onChange={(event) => setTopic(event.target.value)} /></div>
        </div>
        <fieldset className="quiz-type-options">
          <legend>Question format</legend>
          <div>{Object.entries(typeLabels).map(([key, label]) => {
            const value = key as QuestionType
            const Icon = typeIcons[value]
            return <label className={type === value ? 'selected' : ''} key={key}>
              <input type="radio" name="quiz-type" value={value} checked={type === value} onChange={() => setType(value)} />
              <Icon size={18} />{label}
            </label>
          })}</div>
        </fieldset>
        <div className="quiz-form-grid quiz-options-grid">
          <div><label htmlFor="quiz-count">Questions</label><input id="quiz-count" type="number" min={1} max={15}
            step={1} required value={count} onChange={(event) => setCount(event.target.value)} /></div>
          <div><label htmlFor="quiz-difficulty">Difficulty</label><select id="quiz-difficulty" value={difficulty}
            onChange={(event) => setDifficulty(event.target.value as Difficulty)}>
            {Object.entries(difficultyLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select></div>
          <div><label htmlFor="quiz-language">Language</label><select id="quiz-language" value={language}
            onChange={(event) => setLanguage(event.target.value as Language)}>
            <option value="en">English</option><option value="hi">हिंदी</option>
          </select></div>
        </div>
      </fieldset>
      {error && <div className="notice warning" role="alert">{error}</div>}
      {busy && <p className="quiz-note" role="status">Building questions and checking their PDF references…</p>}
      <button className="button primary quiz-generate" disabled={!canGenerate} type="submit">
        {busy ? <><LoaderCircle className="spinner" size={18} />Generating…</> : <>Generate quiz <ArrowRight size={18} /></>}
      </button>
    </form>
  </section>
}
