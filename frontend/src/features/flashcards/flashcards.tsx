import '../practice.css'
import { useEffect, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, ArrowRight, Check, Layers3, LoaderCircle, Pencil, Plus, RotateCcw, Star, Trash2 } from 'lucide-react'
import { Link, useSearchParams } from 'react-router-dom'
import { citationHref, citationLabel } from '../tutor/source'
import { errorMessage } from '../../api/client'
import { useSession } from '../auth/session'
import { eventTime } from '../learning/presentation'
import { deleteDeck, loadCards, loadDeck, loadDecks, renameDeck, reviewCard, reviewHistory, updateFavorite,
  type Card, type CardMode, type Deck, type Rating } from './api'
import { DeckGenerator } from './generator'

const modes: { id: CardMode; label: string }[] = [
  { id: 'due', label: 'Due now' }, { id: 'all', label: 'All cards' }, { id: 'favorites', label: 'Favorites' },
]
const ratings: { id: Rating; label: string; description: string }[] = [
  { id: 'difficult', label: 'Difficult', description: 'I forgot it' },
  { id: 'medium', label: 'Medium', description: 'I recalled it with effort' },
  { id: 'easy', label: 'Easy', description: 'I recalled it quickly' },
]

export default function FlashcardStudio() {
  const { user } = useSession()
  const owner = user?.id ?? ''
  const root = ['flashcards', owner]
  const cache = useQueryClient()
  const [params, setParams] = useSearchParams()
  const deckId = params.get('deck')
  const [creating, setCreating] = useState(!!params.get('source'))
  const [deckPage, setDeckPage] = useState(1)
  const [mode, setMode] = useState<CardMode>('due')
  const [page, setPage] = useState(1)
  const [index, setIndex] = useState(0)
  const [flippedId, setFlippedId] = useState<string | null>(null)
  const [historyOpen, setHistoryOpen] = useState(false)
  const [historyPage, setHistoryPage] = useState(1)
  const [notice, setNotice] = useState<{ error: boolean; text: string } | null>(null)
  const [busy, setBusy] = useState<Rating | 'favorite' | 'deck' | null>(null)
  const [deckAction, setDeckAction] = useState<'rename' | 'delete'>('rename')
  const [deckTitle, setDeckTitle] = useState('')
  const dialog = useRef<HTMLDialogElement>(null)
  const reviewRequest = useRef<{ cardId: string; submission: string; rating: Rating } | null>(null)
  const mounted = useRef(false)
  useEffect(() => { mounted.current = true; return () => { mounted.current = false } }, [])

  const decks = useQuery({ queryKey: [...root, 'decks', deckPage], queryFn: () => loadDecks(deckPage), retry: false })
  const deck = useQuery({ queryKey: [...root, 'deck', deckId], queryFn: () => loadDeck(deckId!), enabled: !!deckId, retry: false })
  const key = [...root, 'cards', deckId, mode, page]
  const cards = useQuery({ queryKey: key, queryFn: () => loadCards(deckId, mode, page), retry: false, enabled: !creating })
  const items = cards.data?.items ?? []
  const position = Math.min(index, Math.max(0, items.length - 1))
  const current = items[position]
  const flipped = !!current && flippedId === current.id
  const history = useQuery({
    queryKey: [...root, 'reviews', current?.id, historyPage],
    queryFn: () => reviewHistory(current.id, historyPage),
    enabled: !!current && historyOpen, retry: false,
  })

  function resetCard() {
    setFlippedId(null)
    setHistoryOpen(false)
    setHistoryPage(1)
  }

  function choose(deck: string | null) {
    setParams(deck ? { deck } : {})
    setCreating(false)
    setPage(1)
    setIndex(0)
    setNotice(null)
    resetCard()
  }

  function nextCard(move: -1 | 1) {
    resetCard()
    const next = position + move
    if (next >= 0 && next < items.length) setIndex(next)
    else if (move === 1 && cards.data?.has_more) { setPage(page + 1); setIndex(0) }
    else if (move === -1 && page > 1) { setPage(page - 1); setIndex(Number.MAX_SAFE_INTEGER) }
  }

  async function favorite(card: Card) {
    if (busy) return
    setBusy('favorite')
    setNotice(null)
    try {
      const saved = await updateFavorite(card.id, !card.favorite)
      cache.setQueryData<typeof cards.data>(key, (prior) => prior ? {
        ...prior, items: prior.items.map((item) => item.id === saved.id ? saved : item),
      } : prior)
      await cache.invalidateQueries({ queryKey: root })
    } catch (failure) {
      setNotice({ error: true, text: errorMessage(failure) })
    } finally {
      setBusy(null)
    }
  }

  async function rate(card: Card, rating: Rating) {
    if (busy) return
    setBusy(rating)
    setNotice(null)
    let attempt = reviewRequest.current
    if (!attempt || attempt.cardId !== card.id || attempt.rating !== rating) {
      attempt = { cardId: card.id, submission: crypto.randomUUID(), rating }
      reviewRequest.current = attempt
    }
    try {
      const review = await reviewCard(card.id, attempt.submission, rating)
      reviewRequest.current = null
      setNotice({ error: false, text: 'Next review in ' + review.interval_days + (review.interval_days === 1 ? ' day.' : ' days.') })
      resetCard()
      if (mode === 'due') {
        cache.setQueryData<typeof cards.data>(key, (prior) => prior ? {
          ...prior, items: prior.items.filter((item) => item.id !== card.id),
        } : prior)
        if (items.length === 1 && page > 1) { setPage(page - 1); setIndex(0) }
      } else if (position + 1 < items.length) {
        setIndex(position + 1)
      }
      await cache.invalidateQueries({ queryKey: root })
      void cache.invalidateQueries({ queryKey: ['learning', owner, 'dashboard'] })
    } catch (failure) {
      setNotice({ error: true, text: errorMessage(failure) })
    } finally {
      setBusy(null)
    }
  }

  function manage(action: 'rename' | 'delete') {
    if (!deck.data) return
    setDeckAction(action)
    setDeckTitle(deck.data.title)
    setNotice(null)
    dialog.current?.showModal()
  }

  async function applyDeckAction() {
    if (!deckId || busy) return
    setBusy('deck')
    setNotice(null)
    try {
      if (deckAction === 'rename') await renameDeck(deckId, deckTitle.trim())
      else {
        await deleteDeck(deckId)
        choose(null)
        cache.removeQueries({ queryKey: [...root, 'deck', deckId] })
      }
      dialog.current?.close()
      await cache.invalidateQueries({ queryKey: root })
    } catch (failure) {
      setNotice({ error: true, text: errorMessage(failure) })
    } finally {
      setBusy(null)
    }
  }

  return <section className="practice-page flashcards-page">
    <header className="practice-heading">
      <div><h1>Flashcards</h1><p className="subdued">Recall what you learned and return when a card is due.</p></div>
      {!creating && <button className="button primary" onClick={() => { setCreating(true); setNotice(null) }}><Plus size={18} />Create deck</button>}
    </header>
    <div className="practice-layout">
      <aside className="practice-panel practice-sidebar" aria-label="Flashcard decks">
        <h2>Your decks</h2>
        <button className="practice-all-decks" aria-current={!deckId && !creating ? 'true' : undefined} onClick={() => choose(null)}>
          <Layers3 size={17} />All decks</button>
        {decks.isPending && <p className="practice-empty" role="status">Loading decks…</p>}
        {decks.isError && <p className="notice warning" role="alert">{errorMessage(decks.error)}
          <button className="text-link" onClick={() => void decks.refetch()}>Try again</button></p>}
        {decks.data?.items.length === 0 && <p className="practice-empty">Create your first deck to start reviewing.</p>}
        {!!decks.data?.items.length && <ul className="practice-list">{decks.data.items.map((item) => <li key={item.id}>
          <button type="button" aria-current={item.id === deckId && !creating ? 'true' : undefined} onClick={() => choose(item.id)}>
            <span><strong>{item.title}</strong><small>{item.due_count} due · {item.card_count} cards</small></span><ArrowRight size={16} />
          </button>
        </li>)}</ul>}
        {(deckPage > 1 || decks.data?.has_more) && <div className="practice-pagination">
          <button className="icon-button" aria-label="Previous decks" disabled={deckPage === 1} onClick={() => setDeckPage(deckPage - 1)}><ArrowLeft size={17} /></button>
          <span>Page {deckPage}</span>
          <button className="icon-button" aria-label="More decks" disabled={!decks.data?.has_more} onClick={() => setDeckPage(deckPage + 1)}><ArrowRight size={17} /></button>
        </div>}
      </aside>
      {creating ? <DeckGenerator preselect={params.get('source')} owner={owner} initialLanguage={user?.language ?? 'en'} onCancel={() => setCreating(false)}
        onCreated={(item) => {
          if (!mounted.current) return
          choose(item.id)
          setMode('due')
          setDeckPage(1)
          cache.setQueryData([...root, 'deck', item.id], item)
          void cache.invalidateQueries({ queryKey: root })
        }} /> : <div className="practice-panel review-board">
        <header className="review-heading">
          <div><h2>{deck.data?.title ?? 'Review queue'}</h2>
            {deck.data && <small>{deck.data.due_count} due · {deck.data.favorite_count} favorites</small>}</div>
          {deck.data && <div>
            <button className="icon-button" aria-label="Rename deck" title="Rename deck" disabled={busy !== null} onClick={() => manage('rename')}><Pencil size={17} /></button>
            <button className="icon-button practice-danger" aria-label="Delete deck" title="Delete deck" disabled={busy !== null} onClick={() => manage('delete')}><Trash2 size={17} /></button>
          </div>}
        </header>
        <div className="practice-modes" role="group" aria-label="Flashcard view">
          {modes.map(({ id, label }) => <button key={id} aria-pressed={id === mode} onClick={() => {
            setMode(id); setPage(1); setIndex(0); setNotice(null); resetCard()
          }}>{label}</button>)}
        </div>
        {notice && !dialog.current?.open && <div className={'notice' + (notice.error ? ' warning' : '')}
          role={notice.error ? 'alert' : 'status'}>{notice.text}</div>}
        {cards.isPending && <div className="practice-empty" role="status"><LoaderCircle size={23} className="spinner" />Loading cards…</div>}
        {cards.isError && <div className="notice warning" role="alert">{errorMessage(cards.error)}
          <button className="text-link" onClick={() => void cards.refetch()}>Try again</button></div>}
        {cards.data && !current && <div className="practice-empty review-empty"><Check size={30} />
          <strong>{mode === 'due' ? 'No cards due now' : mode === 'favorites' ? 'No favorites yet' : 'This queue is empty'}</strong>
          <p>{mode === 'due' ? 'Browse your deck or check back after your next scheduled review.'
            : mode === 'favorites' ? 'Star a card to find it here again.' : 'Generate a deck to add study cards.'}</p>
          {mode === 'due' && decks.data?.items.length ? <button className="button quiet" onClick={() => { setMode('all'); setPage(1); setIndex(0) }}>Browse all cards</button>
            : <button className="button quiet" onClick={() => setCreating(true)}>Create a deck</button>}
        </div>}
        {current && <>
          <div className="review-card-top"><span>Card {(page - 1) * 20 + position + 1}{current.due ? ' · Due now' : ''}</span>
            <button className="icon-button card-favorite" aria-label="Favorite card" title="Favorite card" aria-pressed={current.favorite}
              disabled={busy !== null} onClick={() => void favorite(current)}><Star size={20} fill={current.favorite ? 'currentColor' : 'none'} /></button>
          </div>
          <button type="button" className={'review-flip' + (flipped ? ' flipped' : '')} aria-label={flipped ? 'Show question' : 'Show answer'}
            onClick={() => setFlippedId(flipped ? null : current.id)}>
            <span className="review-face review-front" aria-hidden={flipped}>
              <span className="practice-kicker">Question</span><strong>{current.front}</strong><small><RotateCcw size={15} />Show answer</small>
            </span>
            <span className="review-face review-back" aria-hidden={!flipped}>
              <span className="practice-kicker">Answer</span><strong>{current.back}</strong><small><RotateCcw size={15} />Show question</small>
            </span>
          </button>
          {flipped && current.citation && <Link className="review-source" to={citationHref(current.citation)}>{citationLabel(current.citation)}</Link>}
          {current.due ? <div className="review-ratings" role="group" aria-label="Rate your recall">
            {ratings.map((item) => <button className={'review-rating ' + item.id} key={item.id} disabled={!flipped || busy !== null}
              onClick={() => void rate(current, item.id)}><strong>{item.label}</strong><small>{item.description}</small></button>)}
          </div> : <p className="practice-note">Next review {eventTime(current.due_at)}.</p>}
          <div className="review-navigation">
            <button className="icon-button" aria-label="Previous card" disabled={busy !== null || position === 0 && page === 1}
              onClick={() => nextCard(-1)}><ArrowLeft size={20} /></button>
            <button className="text-link" aria-expanded={historyOpen} onClick={() => { setHistoryOpen(!historyOpen); setHistoryPage(1) }}>Review history</button>
            <button className="icon-button" aria-label="Next card" disabled={busy !== null || position + 1 >= items.length && !cards.data?.has_more}
              onClick={() => nextCard(1)}><ArrowRight size={20} /></button>
          </div>
          {historyOpen && <section className="review-history" aria-label="Card review history">
            {history.isPending && <p role="status">Loading reviews…</p>}
            {history.isError && <p role="alert">{errorMessage(history.error)}</p>}
            {history.data?.items.length === 0 && <p>This card has no reviews yet.</p>}
            {!!history.data?.items.length && <ul>{history.data.items.map((review) => <li key={review.id}>
              <strong>{review.rating[0].toUpperCase() + review.rating.slice(1)}</strong>
              <span>{eventTime(review.reviewed_at)} · {review.interval_days} {review.interval_days === 1 ? 'day' : 'days'} until next review</span>
            </li>)}</ul>}
            {(historyPage > 1 || history.data?.has_more) && <div className="practice-pagination">
              <button className="icon-button" aria-label="Previous reviews" disabled={historyPage === 1} onClick={() => setHistoryPage(historyPage - 1)}><ArrowLeft size={16} /></button>
              <span>Page {historyPage}</span>
              <button className="icon-button" aria-label="More reviews" disabled={!history.data?.has_more} onClick={() => setHistoryPage(historyPage + 1)}><ArrowRight size={16} /></button>
            </div>}
          </section>}
        </>}
      </div>}
    </div>
    <dialog className="practice-dialog" ref={dialog} aria-labelledby="deck-dialog-title" onCancel={(event) => {
      if (busy) event.preventDefault()
    }} onClose={() => setNotice(null)}>
      <h2 id="deck-dialog-title">{deckAction === 'rename' ? 'Rename deck' : 'Delete this deck?'}</h2>
      <form className="practice-form" onSubmit={(event) => { event.preventDefault(); void applyDeckAction() }}>
        {deckAction === 'rename' ? <div><label htmlFor="rename-deck">Deck name</label>
          <input id="rename-deck" value={deckTitle} required maxLength={100} onChange={(event) => setDeckTitle(event.target.value)} /></div>
          : <p>This removes the cards and their review history.</p>}
        {notice?.error && <div className="notice warning" role="alert">{notice.text}</div>}
        <div className="practice-form-actions">
          <button className="button quiet" type="button" disabled={busy !== null} onClick={() => dialog.current?.close()}>Cancel</button>
          <button type="submit" className={'button ' + (deckAction === 'rename' ? 'primary' : 'practice-delete')}
            disabled={busy !== null || deckAction === 'rename' && !deckTitle.trim()}>{deckAction === 'rename' ? 'Save deck name' : 'Delete deck'}</button>
        </div>
      </form>
    </dialog>
  </section>
}
