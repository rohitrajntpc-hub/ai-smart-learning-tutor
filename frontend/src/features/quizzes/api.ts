import { api, withAccess } from '../../api/client'
import type { Citation } from '../tutor/api'

export type QuestionType = 'mcq' | 'true_false' | 'short_answer'
export type Difficulty = 'beginner' | 'intermediate' | 'advanced'
export type Language = 'en' | 'hi'

export type GenerateQuiz = {
  document_id: string
  source_page?: number
  source_start?: number
  subject: string
  topic: string | null
  count: number
  difficulty: Difficulty
  question_type: QuestionType
  language: Language
}

export type QuizSummary = {
  id: string
  source_filename: string
  subject: string
  topic: string | null
  question_type: QuestionType
  difficulty: Difficulty
  language: Language
  question_count: number
  created_at: string
  attempt_count: number
}

export type Option = { id: string; text: string }
export type Question = { id: string; position: number; text: string; options: Option[] }
export type Quiz = QuizSummary & { questions: Question[] }
export type Attempt = { id: string; correct_count: number; total_questions: number; submitted_at: string }
export type AnswerReview = {
  question: Question
  submitted_answer: string | null
  correct_answer: string
  is_correct: boolean
  explanation: string
  feedback: string | null
  citation: Citation | null
}
export type ReviewItem = { quiz_id: string; subject: string; topic: string | null; answer: AnswerReview }
export type DailyReview = { items: ReviewItem[]; has_more: boolean }
export type PracticePreset = { source: Citation; question: string }
export const dailyReviewKey = (owner: string) => ['quizzes', owner, 'daily-review']

export function displayAnswer(review: AnswerReview, value: string | null) {
  if (value === null) return 'Unanswered'
  return review.question.options.find((option) => option.id === value)?.text ?? value
}

export type QuizResult = { attempt: Attempt; answers: AnswerReview[] }
export type Results = { attempts: Attempt[]; result: QuizResult | null; has_more: boolean }

const quizzesPath = '/quizzes'
const quizPath = (id: string) => quizzesPath + '/' + encodeURIComponent(id)

export const typeLabels: Record<QuestionType, string> = {
  mcq: 'Multiple choice', true_false: 'True / false', short_answer: 'Short answer',
}

export const difficultyLabels: Record<Difficulty, string> = {
  beginner: 'Beginner', intermediate: 'Intermediate', advanced: 'Advanced',
}

export function quizTitle(quiz: QuizSummary) {
  return quiz.topic || quiz.subject
}

export function scorePercent(attempt: Attempt) {
  return Math.round(100 * attempt.correct_count / attempt.total_questions)
}

export async function quizLibrary(page: number) {
  return (await withAccess(() => api.get<{ items: QuizSummary[]; has_more: boolean }>(quizzesPath, { params: { page } }))).data
}

export async function loadDailyReview() {
  return (await withAccess(() => api.get<DailyReview>(quizzesPath + '/daily-review'))).data
}

export async function generateQuiz(data: GenerateQuiz) {
  return (await withAccess(() => api.post<Quiz>(quizzesPath + '/generate', data, { timeout: 330_000 }))).data
}

export async function getQuiz(id: string) {
  return (await withAccess(() => api.get<Quiz>(quizPath(id)))).data
}

export async function submitQuiz(id: string, submissionId: string, answers: Record<string, string>) {
  return (await withAccess(() => api.post<QuizResult>(quizPath(id) + '/submit', {
    submission_id: submissionId, answers,
  }, { timeout: 240_000 }))).data
}

export async function getResults(id: string, attemptId: string | undefined, page: number) {
  return (await withAccess(() => api.get<Results>(quizPath(id) + '/results', {
    params: { attempt_id: attemptId, page },
  }))).data
}
