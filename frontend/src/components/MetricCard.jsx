function MetricCard({ title, value, unit = '', description, icon: Icon, color = 'blue' }) {
  const iconColors = {
    blue: 'bg-blue-500/10 text-blue-400',
    cyan: 'bg-cyan-500/10 text-cyan-400',
    purple: 'bg-purple-500/10 text-purple-400',
    green: 'bg-green-500/10 text-green-400',
  }

  return (
    <article className="cp-card min-w-0">
      <div className="flex items-center justify-between">
        <p className="text-sm text-slate-400">{title}</p>

        {Icon && (
          <div className={`rounded-lg p-2 ${iconColors[color] || iconColors.blue}`}>
            <Icon size={19} />
          </div>
        )}
      </div>

      <div className="mt-5 flex items-baseline gap-1">
        <span className="text-3xl font-bold text-white">{value}</span>
        {unit && <span className="text-sm text-slate-400">{unit}</span>}
      </div>

      <p className="mt-2 text-xs text-slate-500">{description}</p>
    </article>
  )
}

export default MetricCard
