import {
  Activity,
  LayoutDashboard,
  Server,
  Network,
  ScrollText,
  ClipboardList,
  Cloud,
  Workflow,
  Boxes,
  ShieldCheck,
  Bot,
  ChevronLeft,
  ChevronRight,
} from 'lucide-react'

const navigation = [
  {
    heading: 'OVERVIEW',
    items: [
      { label: 'Dashboard', icon: LayoutDashboard },
    ],
  },
  {
    heading: 'MONITORING',
    items: [
      { label: 'Servers', icon: Server },
      { label: 'Forecasting', icon: Activity },
      { label: 'Network', icon: Network },
      { label: 'Incidents', icon: ClipboardList },
      { label: 'Logs', icon: ScrollText },
    ],
  },
  {
    heading: 'DEVOPS',
    items: [
      { label: 'Terraform', icon: Cloud },
      { label: 'Ansible', icon: Workflow },
      { label: 'Kubernetes', icon: Boxes },
    ],
  },
  {
    heading: 'SECURITY',
    items: [
      { label: 'Security', icon: ShieldCheck },
      { label: 'AI Assistant', icon: Bot },
    ],
  },
]

function Sidebar({ activePage, onNavigate, collapsed, onToggle }) {
  return (
    <aside
      className={`flex min-h-screen flex-col border-r border-slate-800 bg-[#0b1424] transition-all duration-200 ${
        collapsed ? 'w-20' : 'w-64'
      }`}
    >
      <div className="flex h-20 items-center justify-between border-b border-slate-800 px-5">
        <div className="flex items-center gap-3 overflow-hidden">
          <div className="rounded-lg bg-blue-600 p-2 text-white">
            <Activity size={22} />
          </div>

          {!collapsed && (
            <div className="whitespace-nowrap">
              <h1 className="font-bold">
                CloudPilot <span className="text-cyan-400">AI</span>
              </h1>
              <p className="text-xs text-slate-500">Infrastructure Platform</p>
            </div>
          )}
        </div>

        <button
          onClick={onToggle}
          className="rounded-md p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
          aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
        >
          {collapsed ? <ChevronRight size={17} /> : <ChevronLeft size={17} />}
        </button>
      </div>

      <nav className="flex-1 space-y-7 overflow-y-auto px-3 py-6">
        {navigation.map((group) => (
          <div key={group.heading}>
            {!collapsed && (
              <p className="mb-3 px-3 text-[11px] font-bold tracking-[0.15em] text-slate-500">
                {group.heading}
              </p>
            )}

            <div className="space-y-1">
              {group.items.map((item) => {
                const Icon = item.icon
                const isActive = activePage === item.label

                return (
                  <button
                    key={item.label}
                    onClick={() => onNavigate(item.label)}
                    title={collapsed ? item.label : undefined}
                    className={`flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left text-sm transition ${
                      isActive
                        ? 'bg-blue-600/15 font-semibold text-blue-400'
                        : 'text-slate-400 hover:bg-slate-800 hover:text-white'
                    }`}
                  >
                    <Icon size={19} className="shrink-0" />
                    {!collapsed && <span>{item.label}</span>}
                  </button>
                )
              })}
            </div>
          </div>
        ))}
      </nav>

      {!collapsed && (
        <div className="border-t border-slate-800 p-4">
          <p className="text-xs text-slate-500">CloudPilot AI</p>
          <p className="mt-1 text-xs text-slate-600">Local Development · v0.1.0</p>
        </div>
      )}
    </aside>
  )
}

export default Sidebar
