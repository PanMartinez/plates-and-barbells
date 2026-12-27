/** 90 → "1:30 min", 45 → "45 s", 0 → "no timer". */
export function restText(seconds: number): string {
  if (seconds === 0) return 'no timer'
  if (seconds < 60) return `${seconds} s`
  const rest = seconds % 60
  const minutes = Math.floor(seconds / 60)
  return rest === 0 ? `${minutes} min` : `${minutes}:${String(rest).padStart(2, '0')} min`
}

/** "upper_back" → "Upper back": for keys and lower-case words shown on their own. */
export function sentence(text: string): string {
  const words = text.replaceAll('_', ' ')
  return words.charAt(0).toUpperCase() + words.slice(1)
}
