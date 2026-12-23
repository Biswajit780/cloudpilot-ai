import {
  Inbox,
  Search,
  Database,
  RefreshCw,
} from 'lucide-react'

export default function CloudPilotEmptyState({
  title = 'Nothing to display yet',
  description = 'There are no records available for this view.',
  variant = 'empty',
  onAction,
  actionLabel = 'Refresh',
  compact = false,
}) {
  const Icon = variant === 'filtered'
    ? Search
    : variant === 'first-run'
      ? Database
      : Inbox

  return (
    <div
      role="status"
      className={`flex flex-col items-center justify-center text-center ${
        compact ? 'py-6' : 'rounded-xl border border-dashed border-slate-700 bg-slate-900/30 px-6 py-10'
      }`}
    >
      <div className="mb-3 rounded-full border border-slate-700 bg-slate-800/70 p-3">
        <Icon size={23} className="text-slate-400" />
      </div>
      <h3 className="text-sm font-semibold text-slate-200">{title}</h3>
      <p className="mt-1 max-w-lg text-sm leading-6 text-slate-500">
        {description}
      </p>
      {onAction && (
        <button
          type="button"
          onClick={onAction}
          className="mt-4 inline-flex items-center gap-2 rounded-lg border border-slate-700 px-3 py-2 text-xs font-medium text-slate-300 transition hover:bg-slate-800"
        >
          <RefreshCw size={13} />
          {actionLabel}
        </button>
      )}
    </div>
  )
}
