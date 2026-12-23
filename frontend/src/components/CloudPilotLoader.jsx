import { motion, useReducedMotion } from 'motion/react'
import { Activity } from 'lucide-react'

export default function CloudPilotLoader({
  label = 'Loading CloudPilot AI...',
  fullscreen = false,
}) {
  const reducedMotion = useReducedMotion()

  return (
    <div
      role="status"
      aria-live="polite"
      className={`flex items-center justify-center ${
        fullscreen ? 'min-h-screen' : 'min-h-64'
      } bg-[#080f1d]`}
    >
      <motion.div
        initial={{ opacity: 0, y: reducedMotion ? 0 : 12 }}
        animate={{ opacity: 1, y: 0 }}
        className="flex flex-col items-center"
      >
        <div className="relative mb-6 flex h-20 w-20 items-center justify-center">
          <motion.div
            className="absolute inset-0 rounded-2xl border-2 border-cyan-400/20 border-t-cyan-400"
            animate={reducedMotion ? {} : { rotate: 360 }}
            transition={{
              duration: 1.8,
              repeat: Infinity,
              ease: 'linear',
            }}
          />

          <motion.div
            className="absolute inset-2 rounded-xl border border-blue-400/20"
            animate={reducedMotion ? {} : { scale: [1, 1.08, 1] }}
            transition={{
              duration: 1.8,
              repeat: Infinity,
              ease: 'easeInOut',
            }}
          />

          <Activity size={34} className="text-cyan-400" />
        </div>

        <h2 className="text-xl font-bold tracking-tight text-white">
          CloudPilot <span className="text-cyan-400">AI</span>
        </h2>

        <p className="mt-2 text-sm text-slate-400">{label}</p>

        <div className="mt-5 h-1 w-40 overflow-hidden rounded-full bg-slate-800">
          <motion.div
            className="h-full rounded-full bg-cyan-400"
            initial={{ width: '8%' }}
            animate={reducedMotion ? { width: '100%' } : {
              width: ['8%', '75%', '35%', '90%'],
            }}
            transition={{
              duration: 2,
              repeat: Infinity,
              ease: 'easeInOut',
            }}
          />
        </div>
      </motion.div>
    </div>
  )
}
