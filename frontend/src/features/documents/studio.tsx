import './studio.css'
import { useEffect, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, ArrowRight, CheckCircle2, ChevronRight, CircleAlert, Clock3, CloudUpload, Download, FileText, LoaderCircle, Search, Trash2, X } from 'lucide-react'
import { Link, useSearchParams } from 'react-router-dom'
import { errorMessage } from '../../api/client'
import { useSession } from '../auth/session'
import { clearResume, saveResume } from '../learning/resume'
import { deleteDocument, downloadDocument, getDocument, getPage, isProcessing, listDocuments, uploadDocument, type DocumentList, type StudyDocument } from './api'

const statuses = {
  queued: { title: 'Queued', icon: Clock3 },
  processing: { title: 'Processing', icon: LoaderCircle },
  ready: { title: 'Ready', icon: CheckCircle2 },
  failed: { title: 'Needs attention', icon: CircleAlert },
}

const dateFormat = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short', year: 'numeric' })

function sizeLabel(bytes: number) {
  if (bytes < 1024) return bytes + ' B'
  if (bytes < 1024 * 1024) return Math.round(bytes / 1024) + ' KB'
  return Number((bytes / (1024 * 1024)).toFixed(1)) + ' MB'
}

function StatusLabel({ status }: { status: StudyDocument['status'] }) {
  const { title, icon: Icon } = statuses[status]
  return <span className={'document-status ' + status}><Icon className={status === 'processing' ? 'spinner' : undefined} size={15} />{title}</span>
}

export default function DocumentStudio() {
  const { user } = useSession()
  const [params, setParams] = useSearchParams()
  const [deletedId, setDeletedId] = useState<string | null>(null)
  const routeId = params.get('id')
  const activeId = routeId === deletedId ? null : routeId
  const requestedPage = Number(params.get('page'))
  const initialPage = Number.isSafeInteger(requestedPage) && requestedPage > 0 ? requestedPage : 1
  const [page, setPage] = useState(1)
  const [search, setSearch] = useState('')
  const [filter, setFilter] = useState('')
  const [progress, setProgress] = useState<number | null>(null)
  const [dragging, setDragging] = useState(false)
  const [notice, setNotice] = useState<{ error: boolean; text: string } | null>(null)
  const input = useRef<HTMLInputElement>(null)
  const detail = useRef<HTMLElement>(null)
  const queryClient = useQueryClient()
  const queryRoot = ['documents', user?.id]
  const list = useQuery({
    queryKey: [...queryRoot, 'list', page, filter],
    queryFn: () => listDocuments(page, filter),
    refetchInterval: (result) => result.state.data?.items.some(isProcessing) ? 1500 : false,
    retry: false,
  })

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setFilter(search.trim())
      setPage(1)
    }, 220)
    return () => window.clearTimeout(timer)
  }, [search])

  useEffect(() => {
    if (activeId && window.matchMedia('(max-width: 950px)').matches) {
      detail.current?.scrollIntoView({ block: 'start' })
    }
  }, [activeId])

  async function handleUpload(file: File) {
    if (progress !== null) return
    setNotice(null)
    if (!file.name.toLowerCase().endsWith('.pdf') || (file.type && !['application/pdf', 'application/octet-stream'].includes(file.type))) {
      setNotice({ error: true, text: 'Choose a PDF file.' })
      return
    }
    const limit = list.data?.max_bytes
    if (limit && file.size > limit) {
      setNotice({ error: true, text: 'Choose a PDF up to ' + sizeLabel(limit) + '.' })
      return
    }
    setProgress(0)
    try {
      const document = await uploadDocument(file, (event) => {
        if (event.progress !== undefined) setProgress(Math.round(event.progress * 100))
      })
      setPage(1)
      setSearch('')
      setFilter('')
      setParams({ id: document.id })
      setNotice({ error: false, text: 'PDF uploaded. You can follow its progress below.' })
      void queryClient.invalidateQueries({ queryKey: queryRoot })
    } catch (error) {
      setNotice({ error: true, text: errorMessage(error) })
    } finally {
      setProgress(null)
    }
  }

  return <section className="document-studio">
    <header className="studio-heading">
      <div><h1>My Documents</h1><p className="subdued">Add your study PDFs and explore their extracted text.</p></div>
    </header>
    <div className={'upload-zone' + (dragging ? ' is-dragging' : '')}
      onDragOver={(event) => { event.preventDefault(); if (progress === null) setDragging(true) }}
      onDragLeave={(event) => { if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setDragging(false) }}
      onDrop={(event) => {
        event.preventDefault()
        setDragging(false)
        if (event.dataTransfer.files.length > 1) {
          setNotice({ error: true, text: 'Upload one PDF at a time.' })
        } else if (event.dataTransfer.files[0]) {
          void handleUpload(event.dataTransfer.files[0])
        }
      }}>
      <div className="upload-icon"><CloudUpload size={29} /></div>
      <div className="upload-copy"><strong>Upload a study PDF</strong>
        <p>Drag and drop a text-based or scanned PDF here{list.data ? ' · up to ' + sizeLabel(list.data.max_bytes) : ''}.</p>
        {progress !== null && <div className="upload-progress" role="status">
          <progress value={progress} max={100} aria-label="PDF upload progress" />
          <span>{progress < 100 ? progress + '% uploaded' : 'Saving PDF…'}</span>
        </div>}
      </div>
      <button className="button primary" onClick={() => input.current?.click()} disabled={progress !== null}>Choose PDF</button>
      <input ref={input} hidden type="file" accept=".pdf,application/pdf" aria-label="Choose PDF file"
        onChange={(event) => {
          const file = event.currentTarget.files?.[0]
          event.currentTarget.value = ''
          if (file) void handleUpload(file)
        }} />
    </div>
    {notice && <div className={'notice studio-notice' + (notice.error ? ' warning' : '')}
      role={notice.error ? 'alert' : 'status'}>{notice.text}</div>}
    <div className={'studio-columns' + (activeId ? ' with-detail' : '')}>
      <section className="library" aria-labelledby="library-heading">
        <div className="library-toolbar">
          <h2 id="library-heading">Your library</h2>
          <div className="library-search">
            <Search size={17} aria-hidden="true" />
            <input aria-label="Search documents" placeholder="Search PDFs" value={search} maxLength={120}
              onChange={(event) => setSearch(event.target.value)} />
            {search && <button className="icon-button" aria-label="Clear search" onClick={() => setSearch('')}><X size={16} /></button>}
          </div>
        </div>
        {list.isPending && <div className="library-state" role="status"><LoaderCircle size={21} className="spinner" /> Loading documents…</div>}
        {list.isError && <div className="library-state" role="alert"><p>{errorMessage(list.error)}</p>
          <button className="button quiet" onClick={() => void list.refetch()}>Try again</button></div>}
        {list.data?.items.length === 0 && <div className="library-state">
          <FileText size={30} strokeWidth={1.5} /><strong>{filter ? 'No matching PDFs' : 'Your library is empty'}</strong>
          <p>{filter ? 'Try another name or clear the search.' : 'Upload a PDF to start building your library.'}</p>
        </div>}
        {list.data && list.data.items.length > 0 && <ul className="document-list">
          {list.data.items.map((document) => <li key={document.id}>
            <button className="document-row" aria-pressed={document.id === activeId} onClick={() => setParams({ id: document.id })}>
              <span className="document-icon"><FileText size={21} /></span>
              <span className="document-summary"><strong>{document.filename}</strong><small>
                {document.page_count !== null ? document.page_count + (document.page_count === 1 ? ' page' : ' pages') : sizeLabel(document.size_bytes)}
                {' · '}{dateFormat.format(new Date(document.created_at))}
              </small></span>
              <StatusLabel status={document.status} /><ChevronRight size={17} className="row-arrow" />
            </button>
          </li>)}
        </ul>}
        {(page > 1 || list.data?.has_more) && <div className="library-pagination" aria-label="Document list pagination">
          <button className="icon-button" aria-label="Previous results" disabled={page === 1} onClick={() => setPage(page - 1)}><ArrowLeft size={18} /></button>
          <span>Page {page}</span>
          <button className="icon-button" aria-label="Next results" disabled={!list.data?.has_more} onClick={() => setPage(page + 1)}><ArrowRight size={18} /></button>
        </div>}
      </section>
      {activeId && <section ref={detail} className="document-detail" aria-label="Document details">
        <DocumentDetail key={activeId + ':' + initialPage} id={activeId} initialPage={initialPage} owner={user?.id}
          onClose={() => setParams({})}
          onDeleted={() => {
            clearResume(user?.id, 'document', activeId)
            setDeletedId(activeId)
            setParams({}, { replace: true })
            setNotice({ error: false, text: 'PDF removed from your library.' })
            if (page > 1 && list.data?.items.length === 1) setPage(page - 1)
            const listKey = [...queryRoot, 'list']
            queryClient.setQueriesData<DocumentList>({ queryKey: listKey }, (cached) => cached && {
              ...cached, items: cached.items.filter((item) => item.id !== activeId),
            })
            void queryClient.invalidateQueries({ queryKey: listKey })
          }} />
      </section>}
    </div>
  </section>
}

function DocumentDetail({ id, initialPage, owner, onClose, onDeleted }: { id: string; initialPage: number; owner?: string; onClose: () => void; onDeleted: () => void }) {
  const [page, setPage] = useState(initialPage)
  const [action, setAction] = useState<'download' | 'delete' | null>(null)
  const [error, setError] = useState('')
  const dialog = useRef<HTMLDialogElement>(null)
  const documentQuery = useQuery({
    queryKey: ['documents', owner, 'detail', id],
    queryFn: () => getDocument(id),
    refetchInterval: (result) => result.state.data && isProcessing(result.state.data) ? 1200 : false,
    retry: false,
  })
  const document = documentQuery.data
  const pageQuery = useQuery({
    queryKey: ['documents', owner, 'preview', id, page],
    queryFn: () => getPage(id, page),
    enabled: document?.status === 'ready',
    retry: false,
  })

  useEffect(() => {
    if (document?.status === 'ready' && pageQuery.data) {
      saveResume(owner, { kind: 'document', id, title: document.filename, position: page })
    }
  }, [document?.status, document?.filename, pageQuery.data, owner, id, page])

  async function download() {
    if (!document) return
    setError('')
    setAction('download')
    try {
      await downloadDocument(document)
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setAction(null)
    }
  }

  async function remove() {
    setError('')
    setAction('delete')
    try {
      await deleteDocument(id)
      dialog.current?.close()
      onDeleted()
    } catch (failure) {
      dialog.current?.close()
      setError(errorMessage(failure))
    } finally {
      setAction(null)
    }
  }

  const tutorLink = (prompt: string) => '/app/tutor?' + new URLSearchParams({ source: id, overview: '1', prompt })
  return <>
    <div className="detail-heading">
      <h2>Document details</h2><button className="icon-button" aria-label="Close document details" onClick={onClose}><X size={19} /></button>
    </div>
    {documentQuery.isPending && <p className="detail-muted" role="status">Loading document…</p>}
    {documentQuery.isError && <div role="alert" className="notice warning">{errorMessage(documentQuery.error)}
      <button className="button quiet" onClick={() => void documentQuery.refetch()}>Try again</button></div>}
    {document && <>
      <div className="detail-file">
        <span className="document-icon"><FileText size={22} /></span>
        <div><h3>{document.filename}</h3><p>{sizeLabel(document.size_bytes)} · Added {dateFormat.format(new Date(document.created_at))}</p></div>
      </div>
      <StatusLabel status={document.status} />
      {isProcessing(document) && <p className="detail-muted" role="status">Extracting text in the background. This panel updates automatically.</p>}
      {document.error_message && <div className="notice warning detail-notice" role="alert">{document.error_message}</div>}
      {document.status === 'ready' && document.page_count != null &&
        <p className="detail-muted">{(document.page_count ?? 0) - (document.pages_without_text ?? 0)} of {document.page_count} pages searchable
          {document.ocr_pages ? ' · ' + document.ocr_pages + ' scanned pages read with OCR' : ''}
          {document.pages_without_text ? ' · ' + document.pages_without_text + ' pages need review' : ''}</p>}
      {!!document.pages_to_review?.length && <details className="detail-muted">
        <summary>Pages to review</summary>
        <div className="detail-actions">{document.pages_to_review.map((number) =>
          <button key={number} type="button" className="button quiet" onClick={() => setPage(number)}>Page {number}</button>)}</div>
      </details>}
      {document.status === 'ready' && <div className="page-preview">
        <div className="page-navigation">
          <h3>Page preview</h3>
          <div>
            <button className="icon-button" aria-label="Previous page" disabled={page <= 1} onClick={() => setPage(page - 1)}><ArrowLeft size={16} /></button>
            <span aria-live="polite">{page} / {document.page_count}</span>
            <button className="icon-button" aria-label="Next page" disabled={page >= (document.page_count ?? 1)} onClick={() => setPage(page + 1)}><ArrowRight size={16} /></button>
          </div>
        </div>
        {pageQuery.isPending && <p className="detail-muted" role="status">Loading page…</p>}
        {pageQuery.isError && <p className="detail-muted" role="alert">{errorMessage(pageQuery.error)}</p>}
        {pageQuery.data && <p className="page-excerpt">{pageQuery.data.text || 'No searchable text was found on this page.'}{pageQuery.data.truncated ? '…' : ''}</p>}
      </div>}
      {error && <div className="notice warning detail-notice" role="alert">{error}</div>}
      {document.status === 'ready' && <div className="detail-actions">
        <Link className="button quiet" to={'/app/tutor?' + new URLSearchParams({ source: id, prompt: 'What are the main ideas in this PDF?' })}>Ask about this PDF</Link>
        <Link className="button quiet" to={tutorLink('Summarize the main ideas in this PDF.')}>Summary</Link>
        <Link className="button quiet" to={tutorLink('Make structured study notes from this PDF.')}>Notes</Link>
        <Link className="button quiet" to={tutorLink('List and explain the key concepts in this PDF.')}>Key concepts</Link>
        <Link className="button quiet" to={'/app/quizzes?source=' + id}>Quiz</Link>
        <Link className="button quiet" to={'/app/flashcards?source=' + id}>Flashcards</Link>
      </div>}
      <div className="detail-actions">
        <button className="button quiet" disabled={action !== null} onClick={() => void download()}><Download size={17} />{action === 'download' ? 'Downloading…' : 'Download PDF'}</button>
        <button className="icon-button delete-button" disabled={action !== null} aria-label="Delete PDF" title="Delete PDF" onClick={() => dialog.current?.showModal()}><Trash2 size={18} /></button>
      </div>
      <dialog className="delete-dialog" ref={dialog} aria-labelledby="delete-title"
        onCancel={(event) => { if (action === 'delete') event.preventDefault() }}>
        <h2 id="delete-title">Delete this PDF?</h2>
        <p>{document.filename} and its extracted text will be removed from your library.</p>
        <div>
          <button className="button quiet" disabled={action === 'delete'} onClick={() => dialog.current?.close()}>Cancel</button>
          <button className="button destructive" disabled={action === 'delete'} onClick={() => void remove()}>{action === 'delete' ? 'Deleting…' : 'Delete PDF'}</button>
        </div>
      </dialog>
    </>}
  </>
}
