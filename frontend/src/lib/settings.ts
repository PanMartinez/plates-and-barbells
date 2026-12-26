/** Device settings kept in localStorage. Program rules live on the server. */
const REST_KEY = 'plates.restSeconds'

export const REST_CHOICES = [60, 90, 120, 150, 180, 240] as const

export function getRestSeconds(): number {
  const value = Number(localStorage.getItem(REST_KEY))
  return Number.isFinite(value) && value > 0 ? value : 120
}

export function setRestSeconds(seconds: number): void {
  localStorage.setItem(REST_KEY, String(seconds))
}
