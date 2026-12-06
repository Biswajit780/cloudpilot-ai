import { memo, useMemo } from 'react'
import { Line } from 'react-chartjs-2'

import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  Tooltip,
  Filler,
} from 'chart.js'

ChartJS.register(
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  Tooltip,
  Filler,
)

const chartOptions = {
  responsive: true,
  maintainAspectRatio: false,
  animation: false,
  normalized: true,
  plugins: {
    legend: {
      display: false,
    },
  },
  scales: {
    x: {
      grid: { color: 'rgba(148, 163, 184, 0.08)' },
      ticks: { color: '#64748b' },
    },
    y: {
      min: 0,
      max: 100,
      grid: { color: 'rgba(148, 163, 184, 0.08)' },
      ticks: {
        color: '#64748b',
        callback: (value) => `${value}%`,
      },
    },
  },
}

function ChartCard({ title, subtitle, data, color }) {
  const chartData = useMemo(() => ({
    labels: data.map((item) =>
      new Date(item.timestamp).toLocaleTimeString([], {
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
      }),
    ),
    datasets: [
      {
        label: title,
        data: data.map((item) => item.value),
        borderColor: color,
        backgroundColor: `${color}20`,
        fill: true,
        tension: 0.4,
        pointRadius: 2,
      },
    ],
  }), [data, title, color])

  return (
    <section className="cp-card min-w-0">
      <div className="mb-6">
        <h3 className="font-semibold text-white">{title}</h3>
        <p className="mt-1 text-xs text-slate-500">{subtitle}</p>
      </div>

      <div className="h-64">
        {data.length > 0 ? (
          <Line data={chartData} options={chartOptions} />
        ) : (
          <div className="flex h-full items-center justify-center text-sm text-slate-500">
            Collecting metrics...
          </div>
        )}
      </div>
    </section>
  )
}

export default memo(ChartCard)
