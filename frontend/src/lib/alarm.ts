/**
 * The rest-timer alarm: vibration where the browser supports it (not iOS), a short beep, and a
 * screen flash shown by the timer itself. iOS only plays sound after a tap, so unlockAudio()
 * runs on the Start button.
 */
let context: AudioContext | null = null

export function unlockAudio(): void {
  try {
    context ??= new AudioContext()
    if (context.state === 'suspended') void context.resume()
  } catch {
    context = null
  }
}

function beep(at: number, frequency: number): void {
  if (!context) return
  const oscillator = context.createOscillator()
  const gain = context.createGain()
  oscillator.frequency.value = frequency
  gain.gain.setValueAtTime(0.0001, at)
  gain.gain.exponentialRampToValueAtTime(0.4, at + 0.02)
  gain.gain.exponentialRampToValueAtTime(0.0001, at + 0.25)
  oscillator.connect(gain).connect(context.destination)
  oscillator.start(at)
  oscillator.stop(at + 0.3)
}

export function ringAlarm(): void {
  if ('vibrate' in navigator) navigator.vibrate([250, 120, 250, 120, 400])
  if (context) {
    const now = context.currentTime
    beep(now, 880)
    beep(now + 0.35, 880)
    beep(now + 0.7, 1320)
  }
}
