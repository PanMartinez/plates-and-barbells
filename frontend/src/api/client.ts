import createClient, { type Middleware } from 'openapi-fetch'
import { clearToken, getToken } from '../auth/token'
import type { components, paths } from './schema'

export const API_URL = (import.meta.env.VITE_API_URL ?? 'http://localhost:8000').replace(/\/$/, '')

export type Schemas = components['schemas']
export type WorkoutPlan = Schemas['WorkoutPlan']
export type ItemPlan = Schemas['ItemPlan']
export type ExerciseBrief = Schemas['ExerciseBrief']
export type LastPerformance = Schemas['LastPerformance']
export type TodayOut = Schemas['TodayOut']
export type SetPut = Schemas['SetPut']
export type SessionPut = Schemas['SessionPut']
export type ReportPut = Schemas['ReportPut']
export type PainCheck = Schemas['PainCheck']
export type PainEntry = Schemas['PainEntryOut']
export type LadderMove = Schemas['LadderMove']
export type TargetOut = Schemas['TargetOut']
export type SuggestionOut = Schemas['SuggestionOut']
export type AiTargetsCheck = Schemas['AiTargetsCheck']
export type TokenOut = Schemas['TokenOut']
export type TokenCreated = Schemas['TokenCreated']
export type SessionOut = Schemas['SessionOut']
export type SetOut = Schemas['SetOut']
export type ExerciseOut = Schemas['ExerciseOut']
export type ValidationReport = Schemas['ValidationReport']
export type MealsOut = Schemas['MealsOut']
export type MealPlanDetail = Schemas['MealPlanDetail']
export type RecipeOut = Schemas['RecipeOut']
export type ShoppingItemOut = Schemas['ShoppingItemOut']

/** Called when the API rejects the token, so the app can show the login screen. */
let onUnauthorized: () => void = () => {}
export function setUnauthorizedHandler(handler: () => void): void {
  onUnauthorized = handler
}

const auth: Middleware = {
  onRequest({ request }) {
    const token = getToken()
    if (token) request.headers.set('Authorization', `Bearer ${token}`)
    return request
  },
  onResponse({ response }) {
    if (response.status === 401) {
      clearToken()
      onUnauthorized()
    }
    return response
  },
}

export const api = createClient<paths>({ baseUrl: API_URL })
api.use(auth)

/** Unwrap an openapi-fetch result, throwing on errors so TanStack Query sees them. */
export function unwrap<T>(result: { data?: T; error?: unknown; response: Response }): T {
  if (result.error !== undefined || result.data === undefined) {
    throw new ApiError(result.response.status, result.error)
  }
  return result.data
}

export class ApiError extends Error {
  readonly status: number
  readonly body: unknown
  constructor(status: number, body: unknown) {
    super(`API error ${status}`)
    this.status = status
    this.body = body
  }
}

/** What to tell the user: the server's own explanation when it gave one. */
export function errorText(error: unknown): string {
  const detail =
    error instanceof ApiError ? (error.body as { detail?: unknown } | undefined)?.detail : null
  if (Array.isArray(detail) && detail[0]) {
    // The server names the field: ["body", "steps", 0] and what is wrong with it.
    const { loc = [], msg = '' } = detail[0] as { loc?: Array<string | number>; msg?: string }
    const field = loc
      .slice(1)
      .map((part) => (typeof part === 'number' ? part + 1 : part.replaceAll('_', ' ')))
    return `${field.join(', ')}: ${msg}`
  }
  return typeof detail === 'string' ? detail : 'Could not save. Check the connection and try again.'
}
