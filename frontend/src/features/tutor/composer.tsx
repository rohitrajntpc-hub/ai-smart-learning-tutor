import { useEffect, useState, type RefObject } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowDown, ArrowUp, BookOpen, FileText, ImagePlus, LoaderCircle, Settings2 } from 'lucide-react'
import { errorMessage } from '../../api/client'
import { listSources, retryIndex, type Preferences, type Source, type TutorStatus } from './api'

const statusText: Record<Source['index_status'], string> = {
  ready: 'Ready', queued: 'Waiting to index', indexing: 'Indexing', error: 'Indexing failed',
  unavailable: 'Embeddings unavailable', extracting: 'Extracting PDF', failed: 'Extraction failed',
}
const styleNames = { simple: 'Plain language', examples: 'With examples', technical: 'Technical', steps: 'Step by step' }
const sources = { library: 'My study library', selected: 'Selected sources', general: 'General knowledge' }

type Props = {
  editor: RefObject<HTMLTextAreaElement | null>
  owner: string
  text: string
  image: File | null
  changeImage: (file: File | null) => void
  changeText: (value: string) => void
  preferences: Preferences
  setPreferences: (value: Preferences) => void
  selected: Source[]
  setSelected: (value: Source[]) => void
  status?: TutorStatus
  sourceStrategy: NonNullable<Preferences['source_strategy']>
  sending: boolean
  submit: () => void
}

export function Composer(props: Props) {
  const { editor, owner, text, image, changeImage, changeText, preferences, setPreferences, selected, setSelected, status, sourceStrategy, sending, submit } = props
  const [panel, setPanel] = useState<'sources' | 'preferences' | null>(null)
  const sourceReady = selected.length > 0 && (sourceStrategy !== 'search'
    ? selected.every((item) => !['extracting', 'failed'].includes(item.index_status))
    : status?.retrieval_available && selected.every((item) => item.index_status === 'ready'))
  const needsSource = !image && preferences.scope === 'selected' && !sourceReady
  const canSend = Boolean((text.trim() || image) && !sending && (image ? status?.vision_available
    : status?.tutor_available && !needsSource))
  const sourceLabel = preferences.scope === 'selected' && selected.length
    ? selected.length + ' selected source' + (selected.length > 1 ? 's' : '') : sources[preferences.scope]

  return <form className="tutor-composer" onSubmit={(event) => { event.preventDefault(); if (canSend) submit() }}>
    {panel === 'preferences' && <div className="composer-options" id="tutor-preferences">
      <div><label htmlFor="tutor-language">Language</label><select id="tutor-language" value={preferences.language} onChange={(event) =>
        setPreferences({ ...preferences, language: event.target.value as Preferences['language'] })}><option value="en">English</option><option value="hi">हिंदी</option></select></div>
      <div><label htmlFor="tutor-difficulty">Difficulty</label><select id="tutor-difficulty" value={preferences.difficulty} onChange={(event) =>
        setPreferences({ ...preferences, difficulty: event.target.value as Preferences['difficulty'] })}>
        <option value="beginner">Beginner</option><option value="intermediate">Intermediate</option><option value="advanced">Advanced</option></select></div>
      <div><label htmlFor="tutor-style">Explanation</label><select id="tutor-style" value={preferences.style} onChange={(event) =>
        setPreferences({ ...preferences, style: event.target.value as Preferences['style'] })}>
        {Object.entries(styleNames).map(([value, label]) => <option value={value} key={value}>{label}</option>)}</select></div>
      <div><label htmlFor="tutor-length">Answer length</label><select id="tutor-length" value={preferences.length} onChange={(event) =>
        setPreferences({ ...preferences, length: event.target.value as Preferences['length'] })}>
        <option value="short">Short</option><option value="standard">Standard</option><option value="detailed">Detailed</option></select></div>
    </div>}
    {panel === 'sources' && <div className="composer-sources" id="tutor-sources">
      <label htmlFor="tutor-scope">Answer using</label>
      <select id="tutor-scope" value={preferences.scope} onChange={(event) =>
        setPreferences({ ...preferences, scope: event.target.value as Preferences['scope'] })}>
        {Object.entries(sources).map(([value, label]) => <option value={value} key={value}>{label}</option>)}
      </select>
      {preferences.scope === 'library' && <p>{status?.retrieval_available ? 'Searches indexed PDFs and videos first.' : 'Searches text from ready PDFs and video transcripts.'} If the sources don’t cover the question, the tutor tries general knowledge and labels the answer.</p>}
      {preferences.scope === 'general' && <p>Answers without searching your study sources.</p>}
      {preferences.scope === 'selected' && <SourcePicker owner={owner} chosen={selected} setChosen={setSelected} />}
    </div>}
    {image && <div className="notice"><span>{image.name}</span><button type="button" className="text-link" disabled={sending} onClick={() => changeImage(null)}>Remove image</button></div>}
    <label htmlFor="tutor-question" className="composer-label">Your question</label>
    <textarea id="tutor-question" ref={editor} aria-label="Ask the tutor" aria-describedby={needsSource ? 'tutor-source-hint' : undefined} placeholder={preferences.language === 'hi' ? 'अपना सवाल पूछें…' : 'Ask a question or continue the conversation…'}
      value={text} readOnly={sending} onChange={(event) => changeText(event.target.value)} maxLength={4000} rows={3}
      onKeyDown={(event) => {
        if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
          event.preventDefault()
          if (canSend) submit()
        }
      }} />
    {needsSource && <p id="tutor-source-hint" className="composer-hint" role="status">
      {selected.length ? 'Wait for your study source to finish processing.' : 'Choose a study source or switch to General knowledge to send.'}
    </p>}
    <div className="composer-toolbar">
      <label className="composer-tool image-tool" title={status?.vision_available ? 'Attach image' : 'Configure a vision provider to attach an image'}>
        <ImagePlus size={17} />Image
        <input type="file" accept=".jpg,.jpeg,.png,.webp" aria-label="Attach image" disabled={sending || !status?.vision_available}
          onChange={(event) => { const image = event.target.files?.[0]; event.target.value = ''; if (image) changeImage(image) }} />
      </label>
      <button type="button" className="composer-tool" aria-expanded={panel === 'sources'} aria-controls="tutor-sources"
        aria-label="Choose answer sources" onClick={() => setPanel(panel === 'sources' ? null : 'sources')}><BookOpen size={17} />{sourceLabel}</button>
      <button type="button" className="composer-tool" aria-label="Explanation settings" aria-expanded={panel === 'preferences'}
        aria-controls="tutor-preferences" onClick={() => setPanel(panel === 'preferences' ? null : 'preferences')}><Settings2 size={17} />
        <span>{preferences.language === 'hi' ? 'हिंदी' : 'English'} · {styleNames[preferences.style]}</span></button>
      <button type="submit" className="button primary send-question" aria-label={sending ? 'Sending question' : 'Send question'} disabled={!canSend}>
        {sending ? <LoaderCircle aria-hidden="true" className="spinner" size={17} /> : <ArrowUp aria-hidden="true" size={17} />}
        {sending ? 'Sending…' : 'Send'}
      </button>
    </div>
  </form>
}

function SourcePicker({ owner, chosen, setChosen }: { owner: string; chosen: Source[]; setChosen: (value: Source[]) => void }) {
  const [search, setSearch] = useState('')
  const [filter, setFilter] = useState('')
  const [page, setPage] = useState(1)
  const [error, setError] = useState('')
  const [retrying, setRetrying] = useState<string | null>(null)
  const cache = useQueryClient()
  const query = useQuery({
    queryKey: ['tutor', owner, 'sources', page, filter],
    queryFn: () => listSources(page, filter),
    retry: false,
    refetchInterval: (result) => result.state.data?.items.some((item) => ['queued', 'indexing', 'extracting'].includes(item.index_status)) ? 1600 : false,
  })
  useEffect(() => {
    const timer = window.setTimeout(() => {
      setFilter(search.trim())
      setPage(1)
    }, 200)
    return () => window.clearTimeout(timer)
  }, [search])

  async function retry(id: string) {
    setError('')
    setRetrying(id)
    try {
      await retryIndex(id)
      await cache.invalidateQueries({ queryKey: ['tutor', owner, 'sources'] })
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setRetrying(null)
    }
  }

  return <div className="source-picker">
    <p>Find a PDF or video by filename, then type your question in the message box below.</p>
    {!!chosen.length && <div className="chosen-sources">{chosen.map((item) =>
      <button type="button" key={item.id} onClick={() => setChosen(chosen.filter((entry) => entry.id !== item.id))}
        aria-label={'Remove ' + item.filename}>{item.filename} ×</button>)}</div>}
    <input className="source-search" aria-label="Search answer sources" placeholder="Search filenames" value={search}
      maxLength={120} onChange={(event) => setSearch(event.target.value)}
      onKeyDown={(event) => { if (event.key === 'Enter' && !event.nativeEvent.isComposing) event.preventDefault() }} />
    {query.isPending && <p role="status">Loading sources…</p>}
    {query.isError && <p role="alert">{errorMessage(query.error)}</p>}
    {error && <p role="alert">{error}</p>}
    {query.data?.items.length === 0 && <p>{filter ? 'No matching sources.' : 'Add a PDF or video to get started.'}</p>}
    {!!query.data?.items.length && <ul className="source-list">
      {query.data.items.map((item) => {
        const checked = chosen.some((entry) => entry.id === item.id)
        return <li key={item.id}>
          <label><input type="checkbox" checked={checked} disabled={!checked && (['extracting', 'failed'].includes(item.index_status) || chosen.length >= 8)}
            onChange={() => setChosen(checked ? chosen.filter((entry) => entry.id !== item.id) : [...chosen, item])} />
            <FileText size={16} /><span>{item.filename}</span></label>
          {item.index_status === 'error' ? <button type="button" className="text-link" disabled={retrying !== null}
            onClick={() => void retry(item.id)}>{retrying === item.id ? 'Retrying…' : 'Retry indexing'}</button>
            : <small>{statusText[item.index_status]}</small>}
        </li>
      })}
    </ul>}
    {(page > 1 || query.data?.has_more) && <div className="source-pagination">
      <button type="button" disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</button>
      <button type="button" disabled={!query.data?.has_more} onClick={() => setPage(page + 1)}>More sources <ArrowDown size={14} /></button>
    </div>}
  </div>
}
