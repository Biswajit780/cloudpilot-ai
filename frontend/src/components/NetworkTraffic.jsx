import { useMemo, useState } from 'react'
import { Line } from 'react-chartjs-2'
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  Tooltip,
  Legend,
  Filler,
} from 'chart.js'
import {
  Activity,
  ArrowDownToLine,
  ArrowUpFromLine,
  Radio,
  Server,
  TrendingUp,
} from 'lucide-react'

ChartJS.register(
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  Tooltip,
  Legend,
  Filler,
)

function latestInterfaceTraffic(records) {
  const latest = new Map()

  records
    .filter((item) => item.interface_name !== 'lo')
    .forEach((item) => {
      const current = latest.get(item.interface_name)

      if (!current || new Date(item.timestamp) > new Date(current.timestamp)) {
        latest.set(item.interface_name, item)
      }
    })

  return [...latest.values()]
}

function formatRate(value) {
  return `${Number(value || 0).toFixed(4)} Mbps`
}

const EMPTY_TRAFFIC = []

function NetworkTraffic({ servers, traffic, incidents }) {
  const [selectedServer, setSelectedServer] = useState('all')
  const [selectedInterface, setSelectedInterface] = useState('all')

  const availableServers = servers.filter(
    (server) => server.status === 'ONLINE',
  )

  const activeServer = servers.find(
    (server) => server.server_id === selectedServer,
  )

  const selectedRecords = activeServer
    ? traffic[activeServer.server_id] || EMPTY_TRAFFIC
    : EMPTY_TRAFFIC

  const interfaces = useMemo(() => {
    return [...new Set(
      selectedRecords
        .map((item) => item.interface_name)
        .filter((name) => name && name !== 'lo'),
    )].sort()
  }, [selectedRecords])

  const visibleRecords = selectedRecords.filter((item) =>
    item.interface_name !== 'lo' &&
    (selectedInterface === 'all' || item.interface_name === selectedInterface),
  )

  const chartRecords = useMemo(() => {
    const grouped = new Map()

    visibleRecords.forEach((item) => {
      const point = grouped.get(item.timestamp) || {
        timestamp: item.timestamp,
        download: 0,
        upload: 0,
      }

      point.download += Number(item.download_mbps || 0)
      point.upload += Number(item.upload_mbps || 0)
      grouped.set(item.timestamp, point)
    })

    return [...grouped.values()].sort(
      (a, b) => new Date(a.timestamp) - new Date(b.timestamp),
    )
  }, [visibleRecords])

  const currentRates = useMemo(() => {
    const latest = latestInterfaceTraffic(visibleRecords)

    return latest.reduce(
      (total, item) => ({
        download: total.download + Number(item.download_mbps || 0),
        upload: total.upload + Number(item.upload_mbps || 0),
      }),
      { download: 0, upload: 0 },
    )
  }, [visibleRecords])

  const chartData = {
    labels: chartRecords.map((item) =>
      new Date(item.timestamp).toLocaleTimeString([], {
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
      }),
    ),
    datasets: [
      {
        label: 'Download',
        data: chartRecords.map((item) => item.download),
        borderColor: '#22d3ee',
        backgroundColor: 'rgba(34, 211, 238, 0.10)',
        fill: true,
        tension: 0.35,
        pointRadius: 0,
      },
      {
        label: 'Upload',
        data: chartRecords.map((item) => item.upload),
        borderColor: '#a78bfa',
        backgroundColor: 'rgba(167, 139, 250, 0.08)',
        fill: true,
        tension: 0.35,
        pointRadius: 0,
      },
    ],
  }

  const chartOptions = {
    responsive: true,
    maintainAspectRatio: false,
    animation: false,
    interaction: { mode: 'index', intersect: false },
    plugins: {
      legend: {
        labels: { color: '#cbd5e1', usePointStyle: true },
      },
      tooltip: {
        callbacks: {
          label: (context) =>
            `${context.dataset.label}: ${formatRate(context.raw)}`,
        },
      },
    },
    scales: {
      x: {
        grid: { color: 'rgba(148, 163, 184, 0.08)' },
        ticks: { color: '#64748b', maxTicksLimit: 8 },
      },
      y: {
        beginAtZero: true,
        grid: { color: 'rgba(148, 163, 184, 0.08)' },
        ticks: {
          color: '#64748b',
          callback: (value) => `${value} Mbps`,
        },
      },
    },
  }

  const serverComparison = availableServers.map((server) => {
    const records = traffic[server.server_id] || []
    const latest = latestInterfaceTraffic(records)

    return {
      ...server,
      download: latest.reduce(
        (total, item) => total + Number(item.download_mbps || 0), 0,
      ),
      upload: latest.reduce(
        (total, item) => total + Number(item.upload_mbps || 0), 0,
      ),
      sampleCount: records.length,
    }
  })

  const trafficIncidents = incidents.filter((incident) =>
    incident.status === 'ACTIVE' &&
    incident.component?.toLowerCase().includes('network'),
  )

  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <Activity className="text-cyan-400" size={21} />
            <h3 className="text-lg font-bold text-white">
              Live Network Traffic
            </h3>
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Per-interface throughput and historical traffic trends.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <select
            value={selectedServer}
            onChange={(event) => {
              setSelectedServer(event.target.value)
              setSelectedInterface('all')
            }}
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-200"
          >
            <option value="all">All servers</option>
            {availableServers.map((server) => (
              <option key={server.server_id} value={server.server_id}>
                {server.hostname}
              </option>
            ))}
          </select>

          {activeServer && (
            <select
              value={selectedInterface}
              onChange={(event) => setSelectedInterface(event.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-200"
            >
              <option value="all">All interfaces</option>
              {interfaces.map((name) => (
                <option key={name} value={name}>{name}</option>
              ))}
            </select>
          )}
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <article className="cp-card">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm text-slate-400">Download throughput</p>
              <p className="mt-3 text-2xl font-bold text-cyan-400">
                {formatRate(currentRates.download)}
              </p>
              <p className="mt-1 text-xs text-slate-500">
                Incoming network traffic
              </p>
            </div>
            <ArrowDownToLine className="text-cyan-400" size={27} />
          </div>
        </article>

        <article className="cp-card">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm text-slate-400">Upload throughput</p>
              <p className="mt-3 text-2xl font-bold text-violet-400">
                {formatRate(currentRates.upload)}
              </p>
              <p className="mt-1 text-xs text-slate-500">
                Outgoing network traffic
              </p>
            </div>
            <ArrowUpFromLine className="text-violet-400" size={27} />
          </div>
        </article>
      </div>

      <div className="cp-card">
        <div className="mb-5">
          <h4 className="font-semibold text-white">
            Network Throughput History
          </h4>
          <p className="mt-1 text-xs text-slate-500">
            Download and upload rates over time · Mbps
          </p>
        </div>

        <div className="h-72">
          {chartRecords.length > 0 ? (
            <Line data={chartData} options={chartOptions} />
          ) : (
            <div className="flex h-full items-center justify-center text-sm text-slate-500">
              {activeServer
                ? 'No traffic history available for this selection.'
                : 'Select a server to view its traffic history.'}
            </div>
          )}
        </div>
      </div>

      <div className="cp-card">
        <div className="mb-5 flex items-center gap-2">
          <Server className="text-cyan-400" size={19} />
          <h4 className="font-semibold text-white">
            Per-Server Traffic Comparison
          </h4>
        </div>

        {serverComparison.length === 0 ? (
          <p className="text-sm text-slate-500">
            No online servers available.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[600px] text-left text-sm">
              <thead>
                <tr className="border-b border-slate-700 text-xs text-slate-500">
                  <th className="px-3 py-3">SERVER</th>
                  <th className="px-3 py-3">DOWNLOAD</th>
                  <th className="px-3 py-3">UPLOAD</th>
                  <th className="px-3 py-3">SAMPLES</th>
                </tr>
              </thead>
              <tbody>
                {serverComparison.map((server) => (
                  <tr
                    key={server.server_id}
                    className="border-b border-slate-800 last:border-0"
                  >
                    <td className="px-3 py-4 font-medium text-white">
                      {server.hostname}
                    </td>
                    <td className="px-3 py-4 text-cyan-400">
                      {formatRate(server.download)}
                    </td>
                    <td className="px-3 py-4 text-violet-400">
                      {formatRate(server.upload)}
                    </td>
                    <td className="px-3 py-4 text-slate-400">
                      {server.sampleCount}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="cp-card">
        <div className="mb-4 flex items-center gap-2">
          <TrendingUp className="text-amber-400" size={19} />
          <h4 className="font-semibold text-white">
            Network Traffic Spike Alerts
          </h4>
          <Radio className="ml-auto text-slate-500" size={17} />
        </div>

        {trafficIncidents.length === 0 ? (
          <p className="text-sm text-slate-500">
            No active network traffic incidents.
          </p>
        ) : (
          <div className="space-y-3">
            {trafficIncidents.map((incident) => (
              <div
                key={incident.incident_id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-amber-500/20 bg-amber-500/5 p-3"
              >
                <div>
                  <p className="font-medium text-white">
                    {incident.component}
                  </p>
                  <p className="mt-1 text-xs text-slate-400">
                    {incident.hostname} · {incident.message}
                  </p>
                </div>
                <span className="rounded-full bg-amber-500/10 px-3 py-1 text-xs text-amber-400">
                  {incident.severity}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    </section>
  )
}

export default NetworkTraffic
