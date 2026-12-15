type ItemKind = 'document' | 'video' | 'quiz'
type ResumeItem = { kind: ItemKind; id: string; title: string; position: number; updated: number }

const kindToRoute = { document: 'documents', video: 'videos', quiz: 'quizzes' } as const
const storageKey = (owner: string) => 'tutor-resume:' + owner

function read(owner: string): ResumeItem[] {
  try {
    const items: unknown = JSON.parse(localStorage.getItem(storageKey(owner)) ?? '[]')
    return Array.isArray(items) ? items.filter((item): item is ResumeItem =>
      item && Object.hasOwn(kindToRoute, item.kind) && typeof item.id === 'string' && typeof item.title === 'string'
      && Number.isFinite(item.position) && Number.isFinite(item.updated)).slice(0, 3) : []
  } catch {
    return []
  }
}

function write(owner: string, items: ResumeItem[]) {
  try { localStorage.setItem(storageKey(owner), JSON.stringify(items)) }
  catch { /* The study tools also work when browser storage is blocked. */ }
}

export function saveResume(owner: string | undefined, item: Omit<ResumeItem, 'updated'>) {
  if (owner) write(owner, [{ ...item, updated: Date.now() }, ...read(owner).filter((entry) => entry.kind !== item.kind)])
}

export function clearResume(owner: string | undefined, kind: ItemKind, id: string) {
  if (owner) write(owner, read(owner).filter((item) => item.kind !== kind || item.id !== id))
}

export function latestResume(owner: string | undefined) {
  return owner ? read(owner)[0] : undefined
}

export function resumePath(item: ResumeItem) {
  const params = new URLSearchParams({ id: item.id })
  if (item.kind === 'document') params.set('page', String(item.position))
  if (item.kind === 'video') params.set('t', String(item.position))
  return '/app/' + kindToRoute[item.kind] + '?' + params
}
