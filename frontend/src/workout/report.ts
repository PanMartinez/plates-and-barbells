import type { ReportPut } from '../api/client'
import { sessionPath, type QueuedWrite } from './state'

/** Reports go through the outbox like sets, so they work without a signal. */
export function reportWrite(sessionId: string, report: ReportPut): QueuedWrite {
  return {
    key: `report:${sessionId}`,
    method: 'PUT',
    path: `${sessionPath(sessionId)}/report`,
    body: report,
    coalesce: true,
  }
}

/** The next-day answer. Null means the question was skipped. */
export function painNextDayWrite(sessionId: string, pain: number | null): QueuedWrite {
  return {
    key: `pain-next-day:${sessionId}`,
    method: 'PUT',
    path: `${sessionPath(sessionId)}/pain-next-day`,
    body: { pain },
    coalesce: true,
  }
}
