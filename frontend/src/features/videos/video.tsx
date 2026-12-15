import '../practice.css'
import { useEffect, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, ArrowRight, LoaderCircle, Play, Upload, Video } from 'lucide-react'
import { Link, useSearchParams } from 'react-router-dom'
import { api, apiUrl, errorMessage, withAccess } from '../../api/client'
import { useSession } from '../auth/session'
import { clearResume, saveResume } from '../learning/resume'
import { timestamp } from '../tutor/source'
import { YouTubeTranscriptInput } from './youtube-transcript-input'

type VideoSource = {
  id: string; filename: string; source_type: 'youtube' | 'video'; youtube_id: string | null
  status: 'queued' | 'processing' | 'ready' | 'failed'; error_message: string | null
}
type Timeline = { items: { start: number; end: number; text: string }[]; has_more: boolean }
const pending = (item: VideoSource) => item.status === 'queued' || item.status === 'processing'
const apiPath = (id: string) => '/videos/' + encodeURIComponent(id)

export default function VideoLearning() {
  const { user } = useSession()
  const owner = user?.id
  const cache = useQueryClient()
  const root = ['videos', owner]
  const [params, setParams] = useSearchParams()
  const id = params.get('id')
  const [mode, setMode] = useState<'upload' | 'youtube'>('upload')
  const [file, setFile] = useState<File>()
  const [captions, setCaptions] = useState<File>()
  const [url, setUrl] = useState('')
  const [name, setName] = useState('')
  const [page, setPage] = useState(1)
  const [upload, setUpload] = useState<number | null>(null)
  const [error, setError] = useState('')
  const [form, setForm] = useState(false)
  const list = useQuery({
    queryKey: [...root, 'list', page], retry: false, queryFn: async () => (await withAccess(() =>
      api.get<{ items: VideoSource[]; has_more: boolean; max_mb: number; transcription_available: boolean }>('/videos', { params: { page } }))).data,
    refetchInterval: (value) => value.state.data?.items.some(pending) ? 1600 : false,
  })
  const item = useQuery({
    queryKey: [...root, 'detail', id], enabled: !!id, retry: false,
    queryFn: async () => (await withAccess(() => api.get<VideoSource>(apiPath(id!)))).data,
    refetchInterval: (value) => value.state.data && pending(value.state.data) ? 1500 : false,
  })

  const captionsRequired = list.data?.transcription_available === false

  function resetFiles() {
    setFile(undefined)
    setCaptions(undefined)
  }

  async function submit() {
    if (upload !== null) return
    setUpload(0)
    setError('')
    const data = new FormData()
    if (file) data.append('file', file)
    if (mode === 'upload' && captions) data.append('captions', captions)
    if (mode === 'youtube') { data.append('url', url.trim()); data.append('title', name.trim()) }
    try {
      const response = await withAccess(() => api.post<VideoSource>('/videos/' + mode, data, {
        timeout: 240_000, onUploadProgress: (event) => setUpload(Math.round(100 * (event.progress ?? 0))),
      }))
      setForm(false); resetFiles(); setUrl(''); setName(''); setPage(1)
      setParams({ id: response.data.id })
      void cache.invalidateQueries({ queryKey: root })
    } catch (failure) { setError(errorMessage(failure)) }
    finally { setUpload(null) }
  }

  return <section className="practice-page"><header className="practice-heading"><div>
    <h1>Video Learning</h1><p className="subdued">Study a lecture transcript and jump to the relevant timestamps.</p>
  </div><button className="button primary" type="button" onClick={() => { setForm(!form); resetFiles(); setError('') }} disabled={upload !== null}>
    <Upload size={17} />{form ? 'Close upload' : 'Add video'}</button></header>
    <div className="practice-layout">
      <aside className="practice-panel practice-sidebar" aria-label="Video library"><h2>Your videos</h2>
        {list.isPending && <p role="status">Loading videos…</p>}
        {list.isError && <p role="alert">{errorMessage(list.error)}</p>}
        {!list.data?.items.length && list.isSuccess && <p className="practice-empty">Add a lecture or a YouTube source to begin.</p>}
        <ul className="practice-list">{list.data?.items.map((entry) => <li key={entry.id}>
          <button aria-current={id === entry.id ? 'true' : undefined} onClick={() => { setParams({ id: entry.id }); setForm(false); resetFiles() }}>
            <span><strong>{entry.filename}</strong><small>{entry.status}</small></span><ArrowRight size={17} />
          </button>
        </li>)}</ul>
        {(page > 1 || list.data?.has_more) && <div className="practice-pagination">
          <button className="icon-button" disabled={page === 1} aria-label="Previous videos" onClick={() => setPage(page - 1)}><ArrowLeft size={17} /></button>
          <button className="icon-button" disabled={!list.data?.has_more} aria-label="More videos" onClick={() => setPage(page + 1)}><ArrowRight size={17} /></button></div>}
      </aside>
      {form ? <section className="practice-panel"><h2>Add study material</h2>
        <div className="practice-modes" role="group" aria-label="Video source type">
          <button aria-pressed={mode === 'upload'} disabled={upload !== null} onClick={() => {
            if (mode !== 'upload') { setMode('upload'); resetFiles(); setError('') }
          }}>Lecture file</button>
          <button aria-pressed={mode === 'youtube'} disabled={upload !== null} onClick={() => {
            if (mode !== 'youtube') { setMode('youtube'); resetFiles(); setError('') }
          }}>YouTube link</button>
        </div>
        <form className="practice-form" key={mode} onSubmit={(event) => { event.preventDefault(); void submit() }}>
          {mode === 'youtube' && <>
            <label htmlFor="video-url">YouTube URL</label><input id="video-url" type="url" required value={url} onChange={(event) => setUrl(event.target.value)} />
            <label htmlFor="video-name">Title</label><input id="video-name" maxLength={240} value={name} onChange={(event) => setName(event.target.value)} />
          </>}
          {mode === 'youtube' ? <YouTubeTranscriptInput key={String(captionsRequired)} allowCaptionImport={user?.role === 'admin'}
            maxAudioMb={list.data?.max_mb} transcriptionAvailable={!captionsRequired}
            disabled={upload !== null || list.isPending} onFile={setFile} /> : <>
            <label htmlFor="video-file">Lecture video</label>
            <input id="video-file" type="file" accept=".mp4,.mov,.m4v,.webm" required disabled={upload !== null}
              onChange={(event) => setFile(event.target.files?.[0])} />
            <p className="practice-note">MP4, MOV, M4V, or WebM · up to 15 minutes{list.data ? ' and ' + list.data.max_mb + ' MB.' : '.'}</p>
            <label htmlFor="lecture-captions">Lecture captions {captionsRequired ? '' : '(optional)'}</label>
            <input id="lecture-captions" type="file" accept=".vtt,.srt" required={captionsRequired} disabled={upload !== null}
              aria-describedby="lecture-captions-help" onChange={(event) => setCaptions(event.target.files?.[0])} />
            <p className="practice-note" id="lecture-captions-help">{captionsRequired
              ? 'Attach matching VTT or SRT captions up to 2 MB. Automatic transcription is unavailable on this server.'
              : 'Attach matching VTT or SRT captions up to 2 MB to use their timestamps directly.'}</p>
          </>}
          {error && <div className="notice warning" role="alert">{error}</div>}
          {upload !== null && <progress max={100} value={upload} aria-label="Video upload progress" />}
          <button className="button primary" type="submit" disabled={upload !== null}>{upload !== null ? 'Uploading…' : 'Queue video'}</button>
        </form>
      </section> : item.data ? <VideoDetails key={item.data.id} item={item.data} owner={owner} initial={Number(params.get('t')) || 0}
        onRetry={async (file) => {
          const data = new FormData()
          data.append('captions', file)
          const { data: queued } = await withAccess(() => api.post<VideoSource>(apiPath(item.data.id) + '/captions', data))
          cache.setQueryData([...root, 'detail', queued.id], queued)
          void cache.invalidateQueries({ queryKey: root })
        }} onDelete={async () => {
          await withAccess(() => api.delete(apiPath(item.data.id)))
          clearResume(owner, 'video', item.data.id)
          setParams({}); void cache.invalidateQueries({ queryKey: root })
        }} /> : item.isError ? <div className="notice warning" role="alert">{errorMessage(item.error)}</div>
        : <div className="practice-panel practice-empty"><Video size={29} /><p>{id ? 'Opening video…' : 'Select a video to open its transcript.'}</p></div>}
    </div>
  </section>
}

function VideoDetails({ item, owner, initial, onRetry, onDelete }: {
  item: VideoSource; owner?: string; initial: number; onRetry: (captions: File) => Promise<void>; onDelete: () => Promise<void>
}) {
  const [page, setPage] = useState(1)
  const [time, setTime] = useState(Math.max(0, initial))
  const [play, setPlay] = useState(false)
  const [media, setMedia] = useState('')
  const [busy, setBusy] = useState(false)
  const [removing, setRemoving] = useState(false)
  const [replacement, setReplacement] = useState<File>()
  const [error, setError] = useState('')
  const player = useRef<HTMLVideoElement>(null)
  const lastSaved = useRef(-1)
  function remember(seconds: number) {
    if (!Number.isFinite(seconds)) return
    lastSaved.current = Math.floor(seconds)
    saveResume(owner, { kind: 'video', id: item.id, title: item.filename, position: lastSaved.current })
  }
  useEffect(() => {
    if (item.status === 'ready') {
      saveResume(owner, { kind: 'video', id: item.id, title: item.filename, position: Math.max(0, initial) })
    }
  }, [owner, item.id, item.filename, item.status, initial])
  const timeline = useQuery({
    queryKey: ['videos', item.id, 'transcript', page], enabled: item.status === 'ready', retry: false,
    queryFn: async () => (await withAccess(() => api.get<Timeline>(apiPath(item.id) + '/transcript', { params: { page } }))).data,
  })
  const work = async (operation: () => Promise<void>) => {
    setError(''); setBusy(true)
    try { await operation() } catch (failure) { setError(errorMessage(failure)) } finally { setBusy(false) }
  }
  async function loadPlayer() {
    if (item.youtube_id) {
      setPlay(true)
    } else if (!media && !busy) {
      await work(async () => {
        await withAccess(() => api.post(apiPath(item.id) + '/playback'))
        setMedia(apiUrl(apiPath(item.id) + '/file'))
      })
    }
  }

  function seek(seconds: number) {
    setTime(seconds)
    remember(seconds)
    if (player.current?.readyState) {
      player.current.currentTime = Math.min(seconds, player.current.duration)
    } else {
      void loadPlayer()
    }
  }
  const tutorLink = (prompt: string) => '/app/tutor?' + new URLSearchParams({ source: item.id, prompt, overview: '1' })
  return <section className="practice-panel video-detail"><header className="review-heading"><h2>{item.filename}</h2>
    <button className="button quiet" disabled={busy} onClick={() => setRemoving(!removing)}>Delete video</button></header>
    {removing && <div className="notice warning"><span>Remove this video and its transcript?</span>
      <button className="button practice-delete" disabled={busy} onClick={() => void work(onDelete)}>Confirm deletion</button>
      <button className="button quiet" onClick={() => setRemoving(false)}>Cancel</button></div>}
    {error && <div className="notice warning" role="alert">{error}</div>}
    {pending(item) && <p className="practice-empty" role="status"><LoaderCircle size={19} className="spinner" /> Extracting transcript…</p>}
    {item.error_message && <div className="notice warning" role="alert">{item.error_message}</div>}
    {item.status === 'failed' && item.source_type === 'video' && <form className="practice-form" onSubmit={(event) => {
      event.preventDefault()
      if (replacement) void work(async () => { await onRetry(replacement); setReplacement(undefined) })
    }}>
      <label htmlFor="replacement-captions">Replace lecture captions</label>
      <input id="replacement-captions" type="file" accept=".vtt,.srt" required disabled={busy}
        onChange={(event) => setReplacement(event.target.files?.[0])} />
      <button className="button quiet" type="submit" disabled={busy || !replacement}>Retry with captions</button>
    </form>}
    {item.youtube_id && play ? <iframe className="video-player" title="YouTube lecture"
      src={'https://www.youtube-nocookie.com/embed/' + item.youtube_id + '?start=' + Math.floor(time)} allowFullScreen />
      : media ? <video ref={player} className="video-player" controls crossOrigin="use-credentials" src={media} preload="metadata"
        onLoadedMetadata={(event) => { event.currentTarget.currentTime = Math.min(time, event.currentTarget.duration) }}
        onTimeUpdate={(event) => {
          const seconds = event.currentTarget.currentTime
          if (Math.abs(seconds - lastSaved.current) >= 5) remember(seconds)
        }}
        onSeeked={(event) => remember(event.currentTarget.currentTime)}
        onPause={(event) => remember(event.currentTarget.currentTime)}
        onError={() => { setMedia(''); setError('The video could not play. Open the player to try again.') }} /> : <button className="button quiet" disabled={busy} onClick={() => void loadPlayer()}><Play size={17} />Load player</button>}
    {timeline.isError && <div className="notice warning" role="alert">{errorMessage(timeline.error)}</div>}
    {item.status === 'ready' && <>
      <div className="video-study-actions">
        <Link className="button quiet" to={'/app/tutor?' + new URLSearchParams({ source: item.id })}>Ask about this video</Link>
        <Link className="button quiet" to={tutorLink('Summarize this lecture.')}>Summary</Link>
        <Link className="button quiet" to={tutorLink('Make structured study notes from this lecture.')}>Notes</Link>
        <Link className="button quiet" to={tutorLink('List and explain the key concepts in this lecture.')}>Key concepts</Link>
        <Link className="button quiet" to={'/app/quizzes?source=' + item.id}>Quiz</Link>
        <Link className="button quiet" to={'/app/flashcards?source=' + item.id}>Flashcards</Link>
      </div>
      <h3>Transcript</h3>
      {timeline.isPending && <p className="subdued" role="status">Loading transcript…</p>}
      <ol className="video-transcript">{timeline.data?.items.map(({ start, end, text }, index) => <li key={index}>
        <button className="text-link" onClick={() => seek(start)} aria-label={'Jump to ' + timestamp(start)}>{timestamp(start)}–{timestamp(end)}</button><p>{text}</p>
      </li>)}</ol>
      {(page > 1 || timeline.data?.has_more) && <div className="practice-pagination">
        <button className="icon-button" disabled={page === 1} aria-label="Previous transcript page" onClick={() => setPage(page - 1)}><ArrowLeft size={17} /></button>
        <button className="icon-button" disabled={!timeline.data?.has_more} aria-label="More transcript" onClick={() => setPage(page + 1)}><ArrowRight size={17} /></button>
      </div>}
    </>}
  </section>
}
