import { api, withAccess } from '../../api/client'
import type { Citation } from '../tutor/api'

export type Rating = 'easy' | 'medium' | 'difficult'
export type CardMode = 'due' | 'all' | 'favorites'
export type Deck = {
  id: string
  title: string
  source_filename: string
  topic: string | null
  card_count: number
  due_count: number
  favorite_count: number
}
export type Card = {
  id: string
  deck_id: string
  deck_title: string
  front: string
  back: string
  favorite: boolean
  due: boolean
  due_at: string
  last_reviewed_at: string | null
  citation: Citation | null
}
export type Review = { id: string; rating: Rating; interval_days: number; due_at: string; reviewed_at: string }
export type BuildDeck = { document_id: string; title: string; topic: string | null; count: number; language: 'en' | 'hi' }

const path = '/flashcards'
const deckPath = (id: string) => path + '/decks/' + encodeURIComponent(id)
const cardPath = (id: string) => path + '/' + encodeURIComponent(id)

export async function loadDecks(page: number) {
  return (await withAccess(() => api.get<{ items: Deck[]; has_more: boolean }>(path + '/decks', { params: { page } }))).data
}

export async function loadDeck(id: string) {
  return (await withAccess(() => api.get<Deck>(deckPath(id)))).data
}

export async function generateDeck(request: BuildDeck) {
  return (await withAccess(() => api.post<Deck>(path + '/generate', request, { timeout: 330_000 }))).data
}

export async function renameDeck(id: string, title: string) {
  return (await withAccess(() => api.patch<Deck>(deckPath(id), { title }))).data
}

export async function deleteDeck(id: string) {
  await withAccess(() => api.delete(deckPath(id)))
}

export async function loadCards(deck: string | null, mode: CardMode, page: number) {
  return (await withAccess(() => api.get<{ items: Card[]; has_more: boolean }>(path,
    { params: { deck_id: deck ?? undefined, mode, page } }))).data
}

export async function updateFavorite(id: string, favorite: boolean) {
  return (await withAccess(() => api.patch<Card>(cardPath(id), { favorite }))).data
}

export async function reviewCard(id: string, submission: string, rating: Rating) {
  return (await withAccess(() => api.post<Review>(cardPath(id) + '/review', { submission_id: submission, rating }))).data
}

export async function reviewHistory(id: string, page: number) {
  return (await withAccess(() => api.get<{ items: Review[]; has_more: boolean }>(cardPath(id) + '/reviews',
    { params: { page } }))).data
}
