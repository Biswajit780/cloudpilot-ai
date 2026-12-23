import { motion, useReducedMotion } from 'motion/react'

function SkeletonBlock({ className = '' }) {
  const reducedMotion = useReducedMotion()

  return (
    <motion.div
      aria-hidden="true"
      className={`rounded-lg bg-slate-800/80 ${className}`}
      animate={reducedMotion ? {} : { opacity: [0.5, 0.9, 0.5] }}
      transition={{
        duration: 1.6,
        repeat: Infinity,
        ease: 'easeInOut',
      }}
    />
  )
}

export default function CloudPilotSkeleton({
  variant = 'cards',
  count = 4,
  compact = false,
}) {
  const rows = Array.from({ length: count }, (_, index) => index)

  if (variant === 'charts') {
    return (
      <div
        role="status"
        aria-label="Loading dashboard charts"
        aria-busy="true"
        className="grid gap-5 xl:grid-cols-2"
      >
        {rows.map((item) => (
          <div key={item} className="cp-card space-y-5 p-5">
            <SkeletonBlock className="h-5 w-40" />
            <SkeletonBlock className="h-3 w-56 max-w-full" />
            <SkeletonBlock className="h-56 w-full" />
          </div>
        ))}
        <span className="sr-only">Loading dashboard charts...</span>
      </div>
    )
  }

  if (variant === 'table') {
    return (
      <div
        role="status"
        aria-label="Loading table data"
        aria-busy="true"
        className="cp-card overflow-hidden"
      >
        <div className="flex gap-4 border-b border-slate-800 p-4">
          {Array.from({ length: 5 }, (_, index) => (
            <SkeletonBlock key={index} className="h-4 flex-1" />
          ))}
        </div>
        {rows.map((item) => (
          <div
            key={item}
            className="flex items-center gap-4 border-b border-slate-800/70 p-4"
          >
            <SkeletonBlock className="h-9 w-9 shrink-0 rounded-full" />
            {Array.from({ length: 4 }, (_, index) => (
              <SkeletonBlock
                key={index}
                className={`h-4 flex-1 ${index === 0 ? 'max-w-40' : 'max-w-28'}`}
              />
            ))}
          </div>
        ))}
        <span className="sr-only">Loading table data...</span>
      </div>
    )
  }

  if (variant === 'list') {
    return (
      <div
        role="status"
        aria-label="Loading records"
        aria-busy="true"
        className="space-y-4"
      >
        <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
          {Array.from({ length: 4 }, (_, index) => (
            <div key={index} className="cp-card space-y-3 p-4">
              <SkeletonBlock className="h-3 w-24" />
              <SkeletonBlock className="h-8 w-16" />
            </div>
          ))}
        </div>
        <div className="cp-card space-y-4 p-5">
          {rows.map((item) => (
            <div key={item} className="flex items-center gap-4">
              <SkeletonBlock className="h-10 w-10 shrink-0 rounded-full" />
              <div className="min-w-0 flex-1 space-y-2">
                <SkeletonBlock className="h-4 w-1/3" />
                <SkeletonBlock className="h-3 w-2/3" />
              </div>
              <SkeletonBlock className="h-6 w-20 shrink-0" />
            </div>
          ))}
        </div>
        <span className="sr-only">Loading records...</span>
      </div>
    )
  }

  return (
    <div
      role="status"
      aria-label="Loading dashboard data"
      aria-busy="true"
      className="space-y-5"
    >
      {!compact && (
        <div className="space-y-2">
          <SkeletonBlock className="h-7 w-56" />
          <SkeletonBlock className="h-4 w-80 max-w-full" />
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {rows.map((item) => (
          <div key={item} className="cp-card space-y-3 p-5">
            <SkeletonBlock className="h-3 w-24" />
            <SkeletonBlock className="h-8 w-20" />
            <SkeletonBlock className="h-3 w-32" />
          </div>
        ))}
      </div>

      <div className="grid gap-5 xl:grid-cols-2">
        {Array.from({ length: 2 }, (_, index) => (
          <div key={index} className="cp-card space-y-4 p-5">
            <SkeletonBlock className="h-5 w-36" />
            <SkeletonBlock className="h-3 w-52 max-w-full" />
            <SkeletonBlock className="h-44 w-full" />
          </div>
        ))}
      </div>
      <span className="sr-only">Loading dashboard data...</span>
    </div>
  )
}
