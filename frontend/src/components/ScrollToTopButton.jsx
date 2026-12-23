import { useEffect, useState } from 'react'
import { ArrowUp } from 'lucide-react'

export default function ScrollToTopButton() {
  const [visible, setVisible] = useState(false)

  useEffect(() => {
    const updateVisibility = () => setVisible(window.scrollY > 450)

    updateVisibility()
    window.addEventListener('scroll', updateVisibility, { passive: true })

    return () => window.removeEventListener('scroll', updateVisibility)
  }, [])

  const scrollToTop = () => {
    if (window.__cloudpilotLenis) {
      window.__cloudpilotLenis.scrollTo(0, { duration: 1.05 })
    } else {
      window.scrollTo({ top: 0, behavior: 'smooth' })
    }
  }

  if (!visible) return null

  return (
    <button
      type="button"
      onClick={scrollToTop}
      aria-label="Scroll to top"
      title="Scroll to top"
      className="fixed bottom-6 right-6 z-[100] flex h-11 w-11 items-center justify-center rounded-full border border-cyan-400/30 bg-slate-900/95 text-cyan-300 shadow-xl shadow-black/30 transition hover:-translate-y-1 hover:bg-cyan-500/15 focus:outline-none focus:ring-2 focus:ring-cyan-400"
    >
      <ArrowUp size={19} />
    </button>
  )
}
