import './tutor.css'
import { useEffect, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowDown, ArrowLeft, ArrowRight, BookOpen, Code2, Lightbulb, LoaderCircle, MessageSquare, Pencil, Plus, Sparkles, Trash2 } from 'lucide-react'
import { useSearchParams } from 'react-router-dom'
import { errorMessage } from '../../api/client'
import { useSession } from '../auth/session'
import { deleteChat, getConversation, listChats, loadSource, openChat, renameChat, sendImage, sendQuestion, tutorStatus, type Conversation, type Message, type Preferences, type Rating, type Source } from './api'
import { Composer } from './composer'
import { TutorMessage } from './message'

const hasExtractedText = (item: Source) => !['extracting', 'failed'].includes(item.index_status)

const prompts = [
  { icon: Lightbulb, label: 'Explain a concept', question: 'Explain this concept in simple terms: ' },
  { icon: BookOpen, label: 'Study a PDF', question: 'What are the main ideas in this material?' },
  { icon: Code2, label: 'Walk through an example', question: 'Walk me through an example of ' },
]

export default function Tutor() {
  const { user } = useSession()
  const owner = user?.id ?? ''
  const root = ['tutor', owner]
  const cache = useQueryClient()
  const [params, setParams] = useSearchParams()
  const id = params.get('id')
  const [page, setPage] = useState(1)
  const [showHistory, setShowHistory] = useState(false)
  const linkedPrompt = params.get('prompt')?.slice(0, 4000) ?? ''
  const [text, setText] = useState(linkedPrompt)
  const [image, setImage] = useState<File | null>(null)
  const initialSource = params.get('source')
  const overview = params.get('overview') === '1'
  const [selected, setSelected] = useState<Source[]>([])
  const [preferences, setPreferences] = useState<Preferences>({
    language: user?.language ?? 'en', difficulty: 'beginner', style: 'steps', length: 'standard', scope: params.get('source') ? 'selected' : 'library',
  })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState<'send' | 'create' | 'manage' | null>(null)
  const [pendingText, setPendingText] = useState('')
  const editor = useRef<HTMLTextAreaElement>(null)
  const draftSession = useRef<string | null>(null)
  const chats = useQuery({ queryKey: [...root, 'history', page], queryFn: () => listChats(page), retry: false })
  const status = useQuery({ queryKey: [...root, 'status'], queryFn: tutorStatus, retry: false })

  const incoming = useQuery({
    queryKey: [...root, 'initial-source', initialSource], enabled: !!initialSource, retry: false,
    queryFn: () => loadSource(initialSource!),
    refetchInterval: (query) => ['queued', 'indexing', 'extracting'].includes(query.state.data?.index_status ?? '') ? 1400 : false,
  })
  const linkedSource = incoming.data
  const fallbackToText = !!linkedSource && hasExtractedText(linkedSource) && linkedSource.index_status !== 'ready'
  const needsTextSearch = status.data?.retrieval_available === false || selected.some((item) => item.index_status !== 'ready')
  const usesOverview = !!linkedPrompt && text.trim() === linkedPrompt.trim() && (overview || needsTextSearch)
  const sourceStrategy = preferences.scope !== 'selected' ? 'search' : usesOverview ? 'overview' : needsTextSearch ? 'text' : 'search'
  useEffect(() => {
    if (linkedSource && hasExtractedText(linkedSource)) {
      setSelected([linkedSource])
    }
  }, [linkedSource])

  function selectChat(next: string | null) {
    setImage(null)
    setParams(next ? { id: next } : {})
    setPreferences((current) => ({ ...current, scope: 'library' }))
    setSelected([])
    setShowHistory(false)
    setText('')
    setError('')
    draftSession.current = null
  }

  async function newChat() {
    setBusy('create')
    setError('')
    try {
      const created = await openChat()
      setPage(1)
      selectChat(created.id)
      void cache.invalidateQueries({ queryKey: [...root, 'history'] })
      editor.current?.focus()
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setBusy(null)
    }
  }

  async function submit() {
    if (busy || (!text.trim() && !image)) return
    const question = text.trim() || 'Explain this image step by step.'
    setError('')
    setBusy('send')
    setPendingText(question)
    setText('')
    try {
      let sessionId = id ?? draftSession.current
      if (!sessionId) {
        sessionId = (await openChat()).id
        draftSession.current = sessionId
        void cache.invalidateQueries({ queryKey: [...root, 'history'] })
      }
      const result = image ? await sendImage(sessionId, question, preferences, image)
        : await sendQuestion(sessionId, question, { ...preferences, source_strategy: sourceStrategy },
          preferences.scope === 'selected' ? selected.map((item) => item.id) : [])
      setImage(null)
      cache.setQueryData<Conversation>([...root, 'conversation', sessionId], (previous) => ({
        session: result.session, messages: [...(previous?.messages ?? []), ...result.messages],
        has_older: previous?.has_older ?? false,
      }))
      if (!id) {
        const nextParams = new URLSearchParams({ id: sessionId })
        if (preferences.scope === 'selected' && initialSource && selected.some((source) => source.id === initialSource)) {
          nextParams.set('source', initialSource)
        }
        setParams(nextParams)
        draftSession.current = null
      }
      setPage(1)
      void cache.invalidateQueries({ queryKey: [...root, 'history'] })
    } catch (failure) {
      setError(errorMessage(failure))
      setText((draft) => draft || question)
      if (id) void cache.invalidateQueries({ queryKey: [...root, 'conversation', id] })
    } finally {
      setPendingText('')
      setBusy(null)
    }
  }

  return <section className="tutor-workspace">
    <header className="tutor-title"><h1>AI Tutor</h1><p className="subdued">Ask a question and follow the explanation at your own pace.</p></header>
    <div className="tutor-layout">
      <aside className="chat-history" aria-label="Conversation history">
        <div className="history-top">
          <h2>Conversations</h2>
          <button className="icon-button history-toggle" type="button" aria-label={showHistory ? 'Hide conversations' : 'Show conversations'}
            aria-expanded={showHistory} onClick={() => setShowHistory(!showHistory)}><MessageSquare size={19} /></button>
          <button className="button quiet new-chat" onClick={() => void newChat()} disabled={busy !== null}><Plus size={16} /> New chat</button>
        </div>
        <div className={'history-content' + (showHistory ? ' visible' : '')}>
          {chats.isPending && <p className="history-note" role="status">Loading conversations…</p>}
          {chats.isError && <p className="history-note" role="alert">{errorMessage(chats.error)}
            <button className="text-link" onClick={() => void chats.refetch()}>Try again</button></p>}
          {chats.data?.items.length === 0 && <p className="history-note">New conversations appear here.</p>}
          {!!chats.data?.items.length && <ul>
            {chats.data.items.map((chat) => <li key={chat.id}><button className="history-item" disabled={busy !== null}
              aria-current={chat.id === id ? 'true' : undefined} onClick={() => selectChat(chat.id)}>
              <MessageSquare size={16} /><span>{chat.title}</span></button></li>)}
          </ul>}
          {(page > 1 || chats.data?.has_more) && <div className="history-pagination">
            <button className="icon-button" aria-label="Previous conversations" disabled={page === 1} onClick={() => setPage(page - 1)}><ArrowLeft size={16} /></button>
            <span>Page {page}</span>
            <button className="icon-button" aria-label="More conversations" disabled={!chats.data?.has_more} onClick={() => setPage(page + 1)}><ArrowRight size={16} /></button>
          </div>}
        </div>
      </aside>
      <div className="chat-board">
        {id ? <ConversationPanel key={id} owner={owner} id={id} busy={busy} setBusy={setBusy}
          pendingText={pendingText} onFollowUp={!text.trim() && !image && !busy ? (question) => {
            setText(question)
            setError('')
            editor.current?.focus()
          } : undefined} onTryGeneral={!text.trim() && !image && !busy ? (question) => {
            setPreferences((current) => ({ ...current, scope: 'general' }))
            setText(question)
            setError('')
            editor.current?.focus()
          } : undefined} onDelete={() => { selectChat(null); if ((chats.data?.items.length ?? 0) < 2) setPage(1) }} />
          : <div className="chat-thread">
            <ChatEmpty onPrompt={(question) => {
              setText(question)
              editor.current?.focus()
            }} />
            {busy === 'send' && <Pending text={pendingText} />}
          </div>}
        {error && <div className="notice warning chat-notice" role="alert">{error}</div>}
        {status.isError && <div className="notice warning chat-notice" role="alert">
          {errorMessage(status.error)}<button className="text-link" onClick={() => void status.refetch()}>Check connection</button></div>}
        {status.data && !status.data.tutor_available && <div className="notice chat-notice" role="status">
          AI provider setup is required. Set your provider, model, and API key in the project root <code>.env</code> (next to <code>compose.yaml</code>), then restart the app.
        </div>}
        {initialSource && incoming.isError && <div className="notice warning chat-notice" role="alert">
          {errorMessage(incoming.error)} <button className="text-link" onClick={() => void incoming.refetch()}>Reload source</button></div>}
        {initialSource && linkedSource && linkedSource.index_status !== 'ready' && <div className="notice chat-notice" role="status">
          {fallbackToText ? 'The tutor searches extracted text while embeddings are unavailable.'
            : `Source indexing status: ${linkedSource.index_status}`}</div>}
        <Composer image={image} changeImage={(file) => {
          if (file && file.size > 8 * 1024 * 1024) { setError('Choose an image up to 8 MB.'); return }
          setError(''); setImage(file)
        }} owner={owner} editor={editor} text={text} changeText={setText} preferences={preferences}
          setPreferences={setPreferences} selected={selected} setSelected={setSelected} status={status.data} sourceStrategy={sourceStrategy}
          sending={busy !== null} submit={() => void submit()} />
      </div>
    </div>
  </section>
}

type Busy = 'send' | 'create' | 'manage' | null

function ConversationPanel({ owner, id, busy, setBusy, pendingText, onFollowUp, onTryGeneral, onDelete }: {
  owner: string; id: string; busy: Busy; setBusy: (value: Busy) => void; pendingText: string; onDelete: () => void
  onTryGeneral?: (question: string) => void
  onFollowUp?: (question: string) => void
}) {
  const cache = useQueryClient()
  const key = ['tutor', owner, 'conversation', id]
  const historyKey = ['tutor', owner, 'history']
  const query = useQuery({ queryKey: key, queryFn: () => getConversation(id), retry: false })
  const [older, setOlder] = useState<Message[]>([])
  const [canLoadMore, setCanLoadMore] = useState<boolean | null>(null)
  const [loading, setLoading] = useState(false)
  const [mode, setMode] = useState<'rename' | 'delete'>('rename')
  const [title, setTitle] = useState('')
  const [error, setError] = useState('')
  const dialog = useRef<HTMLDialogElement>(null)
  const thread = useRef<HTMLDivElement>(null)
  const data = query.data
  const messages = [...older, ...(data?.messages ?? [])]
  const latest = messages.at(-1)
  const lastId = latest?.id
  const lastQuestion = messages.at(-2)

  useEffect(() => {
    if (thread.current && (lastId || pendingText)) thread.current.scrollTop = thread.current.scrollHeight
  }, [lastId, pendingText])

  async function loadOlder() {
    if (!messages.length) return
    setLoading(true)
    setError('')
    try {
      const result = await getConversation(id, messages[0].position)
      const previousHeight = thread.current?.scrollHeight ?? 0
      setOlder([...result.messages, ...older])
      setCanLoadMore(result.has_older)
      requestAnimationFrame(() => {
        if (thread.current) thread.current.scrollTop += thread.current.scrollHeight - previousHeight
      })
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setLoading(false)
    }
  }

  function show(next: 'rename' | 'delete') {
    if (!data) return
    setTitle(data.session.title)
    setError('')
    setMode(next)
    dialog.current?.showModal()
  }

  async function manage() {
    setError('')
    setBusy('manage')
    try {
      if (mode === 'rename') {
        const session = await renameChat(id, title.trim())
        cache.setQueryData<Conversation>(key, (previous) => previous ? { ...previous, session } : previous)
      } else {
        await deleteChat(id)
        onDelete()
      }
      dialog.current?.close()
      void cache.invalidateQueries({ queryKey: historyKey })
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setBusy(null)
    }
  }

  function updateRating(messageId: string, rating: Rating | null) {
    const apply = (items: Message[]) => items.map((item) => item.id === messageId ? { ...item, rating } : item)
    setOlder((items) => apply(items))
    cache.setQueryData<Conversation>(key, (previous) => previous ? { ...previous, messages: apply(previous.messages) } : previous)
  }

  return <>
    <header className="conversation-heading"><h2>{data?.session.title ?? 'Conversation'}</h2>
      {data && <div>
        <button type="button" className="icon-button" aria-label="Rename conversation" title="Rename conversation" disabled={busy !== null} onClick={() => show('rename')}><Pencil size={16} /></button>
        <button type="button" className="icon-button" aria-label="Delete conversation" title="Delete conversation" disabled={busy !== null} onClick={() => show('delete')}><Trash2 size={17} /></button>
      </div>}
    </header>
    <div ref={thread} className="chat-thread" aria-label="Messages">
      {query.isPending && <p className="chat-thread-note" role="status">Loading messages…</p>}
      {query.isError && <div className="notice warning" role="alert">{errorMessage(query.error)}</div>}
      {data && !messages.length && !pendingText && <p className="chat-thread-note">Send a question to start this conversation.</p>}
      {(canLoadMore ?? data?.has_older) && <button className="button quiet load-older" onClick={() => void loadOlder()} disabled={loading}>
        {loading ? 'Loading…' : 'Load earlier messages'}<ArrowDown size={15} />
      </button>}
      {messages.map((message, index) => <TutorMessage key={message.id} item={message} session={id}
        question={messages[index - 1]?.role === 'user' ? messages[index - 1].text : undefined}
        onRate={(rating) => updateRating(message.id, rating)} />)}
      {!!latest?.follow_ups?.length && !pendingText && <div className="chat-prompts chat-follow-ups" role="group" aria-label="Suggested follow-up questions">
        {latest.follow_ups.map((question) => <button key={question} type="button" disabled={!onFollowUp}
          onClick={() => onFollowUp?.(question)}><ArrowRight size={15} />{question}</button>)}
      </div>}
      {onTryGeneral && latest?.answer_kind === 'insufficient' && lastQuestion?.role === 'user' &&
        <button className="button quiet load-older" type="button" onClick={() => onTryGeneral(lastQuestion.text)}>
          Try this question with general knowledge
        </button>}
      {pendingText && <Pending text={pendingText} />}
    </div>
    {error && !dialog.current?.open && <div className="notice warning chat-notice" role="alert">{error}</div>}
    <dialog className="tutor-dialog" ref={dialog} aria-labelledby="chat-dialog-title"
      onCancel={(event) => { if (busy === 'manage') event.preventDefault() }} onClose={() => setError('')}>
      <h2 id="chat-dialog-title">{mode === 'rename' ? 'Rename conversation' : 'Delete conversation?'}</h2>
      <form onSubmit={(event) => { event.preventDefault(); void manage() }}>
        {mode === 'rename' ? <label htmlFor="conversation-title">Conversation name
          <input id="conversation-title" value={title} maxLength={120} required onChange={(event) => setTitle(event.target.value)} />
        </label> : <p>This conversation and its messages will be removed.</p>}
        {error && <div className="notice warning" role="alert">{error}</div>}
        <div className="dialog-actions">
          <button type="button" className="button quiet" disabled={busy === 'manage'} onClick={() => dialog.current?.close()}>Cancel</button>
          <button type="submit" className={'button ' + (mode === 'delete' ? 'destructive' : 'primary')}
            disabled={busy === 'manage' || (mode === 'rename' && !title.trim())}>{mode === 'delete' ? 'Delete conversation' : 'Save name'}</button>
        </div>
      </form>
    </dialog>
  </>
}

function Pending({ text }: { text: string }) {
  return <><article className="student-message" aria-label="Your question"><p>{text}</p></article>
    <div className="thinking" role="status"><LoaderCircle className="spinner" size={17} /> Preparing your answer…</div>
  </>
}

function ChatEmpty({ onPrompt }: { onPrompt: (value: string) => void }) {
  return <div className="chat-empty">
    <span className="chat-empty-icon"><Sparkles size={28} /></span>
    <h2>What are you learning today?</h2>
    <p>Start with a question or choose a prompt to make it your own.</p>
    <div className="chat-prompts">
      {prompts.map(({ icon: Icon, label, question }) => <button key={label} type="button" onClick={() => onPrompt(question)}><Icon size={17} />{label}</button>)}
    </div>
  </div>
}
