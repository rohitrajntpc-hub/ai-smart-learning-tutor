import { useEffect, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ArrowRight, LoaderCircle } from 'lucide-react'
import { Link } from 'react-router-dom'
import { errorMessage } from '../../api/client'
import { listSources, loadSource, tutorStatus, type Source } from '../tutor/api'
import { generateDeck, type Deck } from './api'

function ready(item: Source) {
  return item.index_status !== 'extracting' && item.index_status !== 'failed'
}

export function DeckGenerator({ owner, initialLanguage, onCreated, onCancel, preselect }: {
  owner: string; preselect?: string | null; initialLanguage: 'en' | 'hi'; onCreated: (deck: Deck) => void; onCancel: () => void
}) {
  const [source, setSource] = useState<Source | null>(null)
  const [changed, setChanged] = useState(false)
  const [title, setTitle] = useState('')
  const [topic, setTopic] = useState('')
  const [count, setCount] = useState('8')
  const [language, setLanguage] = useState(initialLanguage)
  const [search, setSearch] = useState('')
  const [filter, setFilter] = useState('')
  const [page, setPage] = useState(1)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const status = useQuery({ queryKey: ['tutor', owner, 'status'], queryFn: tutorStatus, retry: false })
  const sources = useQuery({
    queryKey: ['tutor', owner, 'sources', page, filter], queryFn: () => listSources(page, filter), retry: false,
    refetchInterval: (entry) => entry.state.data?.items.some((item) =>
      ['extracting', 'indexing', 'queued'].includes(item.index_status)) ? 1700 : false,
  })
  useEffect(() => {
    const timer = window.setTimeout(() => { setFilter(search.trim()); setPage(1) }, 220)
    return () => window.clearTimeout(timer)
  }, [search])
  const items = sources.data?.items ?? []
  const preset = useQuery({ queryKey: ['tutor', owner, 'source', preselect], enabled: !!preselect && !changed,
    queryFn: () => loadSource(preselect!), refetchInterval: (entry) => entry.state.data?.index_status === 'extracting' ? 1700 : false })
  const preferred = changed ? source : preset.data ?? source
  const current = items.find((item) => item.id === preferred?.id) ?? preferred
  const options = current && !items.some((item) => item.id === current.id) ? [current, ...items] : items
  const amount = Number(count)
  const canGenerate = !!status.data?.tutor_available && !!current && ready(current)
    && !!title.trim() && Number.isInteger(amount) && amount >= 1 && amount <= 20

  async function save() {
    if (!current || !canGenerate || busy) return
    setError('')
    setBusy(true)
    try {
      const result = await generateDeck({ document_id: current.id, title: title.trim(), topic: topic.trim() || null, count: amount, language })
      onCreated(result)
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setBusy(false)
    }
  }

  return <section className="practice-panel deck-generator" aria-labelledby="deck-form-title">
    <h2 id="deck-form-title">Generate a flashcard deck</h2>
    <p className="subdued">Create questions and answers from a source you’ve uploaded.</p>
    {status.data && !status.data.tutor_available && <div className="notice" role="status">
      Set up the AI provider in the project <code>.env</code> to generate flashcards.
    </div>}
    {status.isError && <div className="notice warning" role="alert">{errorMessage(status.error)} <button className="text-link" onClick={() => void status.refetch()}>Check connection</button></div>}
    <form className="practice-form" onSubmit={(event) => { event.preventDefault(); void save() }}>
      <fieldset disabled={busy}>
        <div><label htmlFor="deck-source">Source</label>
          <input aria-label="Filter flashcard sources" value={search} maxLength={120} placeholder="Filter by filename" onChange={(event) => setSearch(event.target.value)} />
          <select id="deck-source" required value={current?.id ?? ''} onChange={(event) => {
            const selected = options.find((item) => item.id === event.target.value) ?? null
            setChanged(true); setSource(selected)
            if (selected && !title.trim()) setTitle(selected.filename.replace(/.[^.]+$/, '').slice(0, 100))
          }}>
            <option value="">Choose study material</option>
            {options.map((item) => <option disabled={!ready(item)} key={item.id} value={item.id}>
              {item.filename}{ready(item) ? '' : item.index_status === 'failed' ? ' · Extraction failed' : ' · Processing'}
            </option>)}
          </select>
          {sources.isPending && <small role="status">Loading sources…</small>}
          {sources.isError && <small role="alert">{errorMessage(sources.error)} <button type="button" className="text-link" onClick={() => void sources.refetch()}>Retry</button></small>}
          {sources.isSuccess && items.length === 0 && <small>{filter ? 'No matching files.' : <Link to="/app/documents">Upload a PDF in My Documents</Link>}</small>}
          {(page > 1 || sources.data?.has_more) && <div className="practice-form-actions">
            <button type="button" className="text-link" disabled={page === 1} onClick={() => setPage(page - 1)}>Previous sources</button>
            <button type="button" className="text-link" disabled={!sources.data?.has_more} onClick={() => setPage(page + 1)}>More sources</button>
          </div>}
        </div>
        <div><label htmlFor="deck-name">Deck name</label><input id="deck-name" value={title} maxLength={100} required onChange={(event) => setTitle(event.target.value)} /></div>
        <div><label htmlFor="deck-topic">Topic <small>optional</small></label><input id="deck-topic" value={topic}
          maxLength={120} placeholder="e.g. Cell membranes" onChange={(event) => setTopic(event.target.value)} />
        </div>
        <div className="practice-fields">
          <div><label htmlFor="deck-count">Cards</label><input id="deck-count" type="number" min={1} max={20} required
            value={count} onChange={(event) => setCount(event.target.value)} /></div>
          <div><label htmlFor="deck-language">Language</label><select id="deck-language" value={language}
            onChange={(event) => setLanguage(event.target.value as 'en' | 'hi')}>
            <option value="en">English</option><option value="hi">हिंदी</option>
          </select></div>
        </div>
      </fieldset>
      {error && <div className="notice warning" role="alert">{error}</div>}
      <div className="practice-form-actions">
        <button className="button quiet" type="button" disabled={busy} onClick={onCancel}>Cancel</button>
        <button className="button primary" disabled={!canGenerate || busy} type="submit">
          {busy ? <><LoaderCircle size={17} className="spinner" />Generating…</> : <>Generate deck <ArrowRight size={17} /></>}
        </button>
      </div>
    </form>
  </section>
}
