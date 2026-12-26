/**
 * Keep the screen on during a session. Browsers release the lock when the page is hidden,
 * so it is taken again whenever the page becomes visible.
 */
import { useEffect } from 'react'

export function useWakeLock(active: boolean): void {
  useEffect(() => {
    if (!active || !('wakeLock' in navigator)) return
    let lock: WakeLockSentinel | null = null
    let cancelled = false

    const acquire = async () => {
      if (document.visibilityState !== 'visible' || cancelled) return
      try {
        lock = await navigator.wakeLock.request('screen')
      } catch {
        // Refused, for example in low-power mode. The app still works.
      }
    }
    const onVisible = () => void acquire()

    void acquire()
    document.addEventListener('visibilitychange', onVisible)
    return () => {
      cancelled = true
      document.removeEventListener('visibilitychange', onVisible)
      void lock?.release()
    }
  }, [active])
}
