import {
  AlertTriangle,
  CheckCircle,
  Cpu,
  HardDrive,
  MemoryStick,
  ShieldAlert,
  ShieldCheck,
  TrendingDown,
  TrendingUp,
} from 'lucide-react'

const RESOURCE_ICONS = {
  CPU: Cpu,
  Memory: MemoryStick,
  Disk: HardDrive,
}

const LEVEL_STYLES = {
  LOW: 'border-emerald-500/20 bg-emerald-500/10 text-emerald-400',
  MEDIUM: 'border-amber-500/20 bg-amber-500/10 text-amber-400',
  HIGH: 'border-orange-500/20 bg-orange-500/10 text-orange-400',
  CRITICAL: 'border-red-500/20 bg-red-500/10 text-red-400',
  UNKNOWN: 'border-slate-500/20 bg-slate-500/10 text-slate-400',
}

function RiskBadge({ level }) {
  return (
    <span
      className={`rounded-full border px-3 py-1 text-xs font-semibold ${
        LEVEL_STYLES[level] || LEVEL_STYLES.UNKNOWN
      }`}
    >
      {level || 'UNKNOWN'}
    </span>
  )
}

function PredictionResourceCard({ prediction }) {
  const Icon = RESOURCE_ICONS[prediction.component] || AlertTriangle
  const trend = Number(prediction.trend_change || 0)
  const TrendIcon = trend > 0 ? TrendingUp : TrendingDown

  return (
    <article className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Icon size={18} className="text-cyan-400" />
          <h4 className="font-semibold text-white">
            {prediction.component}
          </h4>
        </div>
        <RiskBadge level={prediction.risk_level} />
      </div>

      <div className="mt-4 grid grid-cols-2 gap-3">
        <div>
          <p className="text-xs text-slate-500">Current usage</p>
          <p className="mt-1 text-xl font-bold text-white">
            {Number(prediction.current_value).toFixed(1)}%
          </p>
        </div>
        <div>
          <p className="text-xs text-slate-500">Risk score</p>
          <p className="mt-1 text-xl font-bold text-white">
            {prediction.risk_score}/100
          </p>
        </div>
      </div>

      <div className="mt-4">
        <div className="h-2 overflow-hidden rounded-full bg-slate-800">
          <div
            className="h-full rounded-full bg-cyan-500 transition-all"
            style={{
              width: `${Math.min(100, Math.max(0, prediction.risk_score))}%`,
            }}
          />
        </div>
      </div>

      <div className="mt-3 flex items-center gap-2 text-xs text-slate-400">
        <TrendIcon
          size={14}
          className={trend > 0 ? 'text-amber-400' : 'text-emerald-400'}
        />
        Trend: {trend > 0 ? '+' : ''}{trend.toFixed(1)} percentage points
      </div>

      {prediction.evidence?.length > 0 && (
        <div className="mt-4 space-y-2">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Evidence
          </p>
          {prediction.evidence.map((item, index) => (
            <p key={`${prediction.component}-evidence-${index}`} className="text-xs text-slate-300">
              • {item}
            </p>
          ))}
        </div>
      )}

      {prediction.recommendation && (
        <div className="mt-4 rounded-lg bg-slate-800/70 p-3">
          <p className="text-xs font-semibold text-cyan-400">
            Recommended action
          </p>
          <p className="mt-1 text-xs leading-relaxed text-slate-300">
            {prediction.recommendation}
          </p>
        </div>
      )}
    </article>
  )
}

function ServerPrediction({ prediction, loading, error }) {
  if (loading) {
    return (
      <div className="mt-5 rounded-xl border border-slate-800 p-4 text-sm text-slate-400">
        Analyzing recent resource metrics...
      </div>
    )
  }

  if (error) {
    return (
      <div className="mt-5 rounded-xl border border-red-500/20 bg-red-500/10 p-4 text-sm text-red-400">
        Unable to load prediction: {error}
      </div>
    )
  }

  if (!prediction) return null

  if (prediction.status !== 'ANALYZED') {
    return (
      <div className="mt-5 flex items-start gap-3 rounded-xl border border-amber-500/20 bg-amber-500/10 p-4">
        <AlertTriangle size={18} className="mt-0.5 shrink-0 text-amber-400" />
        <div>
          <p className="text-sm font-semibold text-amber-300">
            Prediction unavailable: {prediction.status}
          </p>
          <p className="mt-1 text-xs text-slate-300">
            {prediction.message || 'More recent metrics are required.'}
          </p>
        </div>
      </div>
    )
  }

  const riskLevel = prediction.risk_level || 'UNKNOWN'
  const isElevated = ['HIGH', 'CRITICAL'].includes(riskLevel)
  const StatusIcon = isElevated ? ShieldAlert : ShieldCheck

  return (
    <section className="mt-5 border-t border-slate-800 pt-5">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <StatusIcon
            size={19}
            className={isElevated ? 'text-amber-400' : 'text-emerald-400'}
          />
          <h4 className="font-semibold text-white">
            Incident Prediction
          </h4>
        </div>
        <RiskBadge level={riskLevel} />
      </div>

      <div className="mb-4 rounded-xl border border-slate-800 bg-slate-900/60 p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="text-xs text-slate-500">Overall risk score</p>
            <p className="mt-1 text-3xl font-bold text-white">
              {prediction.risk_score}/100
            </p>
          </div>
          <div className="text-right">
            <p className="text-xs text-slate-500">Primary risk</p>
            <p className="mt-1 text-lg font-semibold text-cyan-400">
              {prediction.primary_risk || 'None'}
            </p>
          </div>
        </div>
        <p className="mt-3 text-xs text-slate-500">
          {prediction.samples_analyzed} historical samples analyzed
        </p>
      </div>

      <div className="grid grid-cols-1 gap-3 lg:grid-cols-3">
        {prediction.predictions?.map((item) => (
          <PredictionResourceCard
            key={item.component}
            prediction={item}
          />
        ))}
      </div>

      <div className="mt-4 flex items-start gap-2 text-xs text-slate-500">
        <CheckCircle size={14} className="mt-0.5 shrink-0" />
        <p>
          Predictions indicate potential resource risk, not confirmed future failures.
        </p>
      </div>
    </section>
  )
}

export default ServerPrediction
