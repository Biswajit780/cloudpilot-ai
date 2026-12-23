import { useEffect } from 'react'
import Lenis from 'lenis'

export default function useSmoothScroll() {
  useEffect(() => {
    const reducedMotion = window.matchMedia(
      '(prefers-reduced-motion: reduce)',
    )

    if (reducedMotion.matches) {
      return undefined
    }

    const lenis = new Lenis({
      autoRaf: true,
      smoothWheel: true,
      duration: 1.05,
    })

    window.__cloudpilotLenis = lenis

    return () => {
      if (window.__cloudpilotLenis === lenis) {
        delete window.__cloudpilotLenis
      }
      lenis.destroy()
    }
  }, [])
}
