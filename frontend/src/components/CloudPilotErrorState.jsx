import { AlertTriangle, RefreshCw } from 'lucide-react'

export default function CloudPilotErrorState({
  title = 'Unable to load data',
  message = 'The request could not be completed. Check your connection and try again.',
  onRetry,
  retrying = false,
  compact = false,
}) {
  return (
    <div
      role="alert"
      className={`flex flex-col gap-3 rounded-xl border border-rose-500/25 bg-rose-500/5 p-4 sm:flex-row sm:items-center sm:justify-between ${
        compact ? '' : 'shadow-sm'
      }`}
    >
      <div className="flex min-w-0 items-start gap-3">
        <AlertTriangle size={19} className="mt-0.5 shrink-0 text-rose-400" />
        <div className="min-w-0">
          <p className="text-sm font-semibold text-rose-300">{title}</p>
          <p className="mt-1 break-words text-sm text-rose-300/80">{message}</p>
        </div>
      </div>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          disabled={retrying}
          className="inline-flex shrink-0 items-center justify-center gap-2 self-start rounded-lg border border-rose-500/30 px-3 py-2 text-xs font-semibold text-rose-200 transition hover:bg-rose-500/10 disabled:cursor-not-allowed disabled:opacity-50 sm:self-center"
        >
          <RefreshCw size={13} className={retrying ? 'animate-spin' : ''} />
          {retrying ? 'Retrying…' : 'Retry'}
        </button>
      )}
    </div>
  )
}
