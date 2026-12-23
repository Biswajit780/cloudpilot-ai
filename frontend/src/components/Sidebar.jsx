import { useEffect, useState } from 'react'
import {
  Activity,
  Boxes,
  BrainCircuit,
  Bell,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ClipboardList,
  Command,
  Gauge,
  Globe,
  LayoutDashboard,
  KeyRound,
  Network,
  ScrollText,
  Server,
  ShieldCheck,
  Trash2,
  Users,
  UsersRound,
} from 'lucide-react'

const navigation = [
  {
    heading: 'OVERVIEW',
    icon: LayoutDashboard,
    items: [
      { label: 'Dashboard', icon: LayoutDashboard, module: 'dashboard' },
    ],
  },
  {
    heading: 'MONITORING',
    icon: Activity,
    items: [
      { label: 'Servers', icon: Server, module: 'servers' },
      { label: 'Services', icon: Globe, module: 'services' },
      { label: 'Network', icon: Network, module: 'network' },
      { label: 'Incidents', icon: ClipboardList, module: 'incidents' },
      { label: 'Logs', icon: ScrollText, module: 'logs' },
      { label: 'Observability', icon: Gauge, module: 'observability' },
      { label: 'Notification Center', icon: Bell, module: 'notifications' },
    ],
  },
  {
    heading: 'INTELLIGENCE',
    icon: BrainCircuit,
    items: [
      { label: 'Fleet Capacity', icon: Gauge, module: 'servers' },
      { label: 'Forecasting', icon: Activity, module: 'forecasting' },
      { label: 'Operations Intelligence', icon: BrainCircuit, module: 'operations' },
      { label: 'AI Operations Command Center', icon: Command, module: 'operations' },
    ],
  },
  {
    heading: 'INFRASTRUCTURE',
    icon: Boxes,
    items: [
      { label: 'Infrastructure', icon: Boxes, module: 'infrastructure' },
      { label: 'Infrastructure Relationships', icon: Network, module: 'infrastructure' },
    ],
  },
  {
    heading: 'SECURITY',
    icon: ShieldCheck,
    items: [
      { label: 'Security', icon: ShieldCheck, module: 'security' },
    ],
  },
  {
    heading: 'ADMINISTRATION',
    icon: Users,
    items: [
      { label: 'User Management', icon: Users, adminOnly: true },
      { label: 'Group Management', icon: UsersRound, adminOnly: true },
      { label: 'Recycle Bin', icon: Trash2, superAdminOnly: true },
      { label: 'Guest Access', icon: KeyRound, superAdminOnly: true },
    ],
  },
]

function getStorageKey(admin) {
  const identity = admin?.guest_id || admin?.user_id || admin?.username || admin?.role || 'default'
  return `cloudpilot-sidebar-groups:${identity}`
}

function getInitialExpandedGroups(storageKey) {
  const defaults = Object.fromEntries(
    navigation.map((group) => [group.heading, true])
  )

  try {
    const saved = localStorage.getItem(storageKey)
    return saved ? { ...defaults, ...JSON.parse(saved) } : defaults
  } catch {
    return defaults
  }
}

function Sidebar({ activePage, onNavigate, collapsed, onToggle, admin }) {
  const permissions = new Set(admin?.permissions || [])
  const isSuperAdmin = admin?.role === 'SUPER_ADMIN'
  const canManageUsers =
    isSuperAdmin ||
    (admin?.role === 'OWNER' && permissions.has('users:manage'))

  const storageKey = getStorageKey(admin)
  const [expandedGroups, setExpandedGroups] = useState(
    () => getInitialExpandedGroups(storageKey)
  )

  function canSee(item) {
    if (item.superAdminOnly) return isSuperAdmin
    if (item.adminOnly) return canManageUsers
    if (isSuperAdmin) return true

    return (
      permissions.has(`${item.module}:read`) ||
      permissions.has(`${item.module}:write`)
    )
  }

  useEffect(() => {
    try {
      localStorage.setItem(storageKey, JSON.stringify(expandedGroups))
    } catch {
      // Navigation remains functional if browser storage is unavailable.
    }
  }, [expandedGroups, storageKey])

  function toggleGroup(heading) {
    setExpandedGroups((current) => ({
      ...current,
      [heading]: !current[heading],
    }))
  }

  return (
    <aside
      className={`flex min-h-screen flex-col border-r border-slate-800/90 bg-[#0a1424] transition-[width] duration-200 ${
        collapsed ? 'w-20' : 'w-64'
      }`}
    >
      {/* Brand header */}
      <div
        className={`flex h-20 shrink-0 items-center border-b border-slate-800/80 ${
          collapsed ? 'justify-center px-3' : 'justify-between px-4'
        }`}
      >
        <div className="flex min-w-0 items-center gap-3">
          <div className="shrink-0 rounded-xl border border-blue-400/20 bg-gradient-to-br from-blue-500 to-cyan-600 p-2.5 text-white shadow-lg shadow-blue-950/30">
            <Activity size={21} />
          </div>

          {!collapsed && (
            <div className="min-w-0">
              <h1 className="whitespace-nowrap text-[15px] font-bold tracking-tight text-white">
                CloudPilot <span className="text-cyan-400">AI</span>
              </h1>
              <p className="mt-0.5 whitespace-nowrap text-[10px] font-medium tracking-wide text-slate-500">
                INFRASTRUCTURE PLATFORM
              </p>
            </div>
          )}
        </div>

        <button
          onClick={onToggle}
          className={`rounded-lg border border-transparent p-1.5 text-slate-500 transition hover:border-slate-700 hover:bg-slate-800 hover:text-white ${
            collapsed ? 'absolute left-[58px] top-[68px] z-10 bg-[#0a1424]' : ''
          }`}
          aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
        >
          {collapsed ? <ChevronRight size={16} /> : <ChevronLeft size={16} />}
        </button>
      </div>

      {/* Navigation: deliberately no independent overflow container */}
      <nav
        aria-label="Main navigation"
        className={`flex-1 px-3 py-5 ${collapsed ? 'space-y-3' : 'space-y-5'}`}
      >
        {navigation.map((group) => {
          const visibleItems = group.items.filter(canSee)
          if (!visibleItems.length) return null

          const GroupIcon = group.icon
          const hasActivePage = visibleItems.some(
            (item) => item.label === activePage
          )
          const isExpanded = Boolean(expandedGroups[group.heading]) || hasActivePage
          const groupId = `navigation-${group.heading
            .toLowerCase()
            .replaceAll(' ', '-')}`

          return (
            <section
              key={group.heading}
              className={`${
                collapsed
                  ? 'border-b border-slate-800/70 pb-3 last:border-0'
                  : ''
              }`}
            >
              {!collapsed && (
                <button
                  type="button"
                  onClick={() => toggleGroup(group.heading)}
                  aria-expanded={isExpanded}
                  aria-controls={groupId}
                  className={`mb-2 flex w-full items-center justify-between rounded-lg px-2.5 py-2 text-left transition hover:bg-slate-800/60 ${
                    hasActivePage ? 'text-slate-200' : 'text-slate-500'
                  }`}
                >
                  <span className="flex items-center gap-2.5">
                    <GroupIcon size={14} className="shrink-0 text-cyan-500/80" />
                    <span className="text-[10px] font-bold tracking-[0.16em]">
                      {group.heading}
                    </span>
                  </span>

                  <ChevronDown
                    size={14}
                    className={`transition-transform duration-200 ${
                      isExpanded ? 'rotate-0' : '-rotate-90'
                    }`}
                  />
                </button>
              )}

              {(collapsed || isExpanded) && (
                <div
                  id={groupId}
                  className="space-y-1"
                >
                  {visibleItems.map((item) => {
                    const Icon = item.icon
                    const isActive = activePage === item.label

                    return (
                      <button
                        key={item.label}
                        type="button"
                        onClick={() => onNavigate(item.label)}
                        title={collapsed ? item.label : undefined}
                        aria-current={isActive ? 'page' : undefined}
                        className={`group relative flex w-full items-center rounded-xl py-2.5 text-left text-[13px] transition-all duration-150 ${
                          collapsed
                            ? 'justify-center px-2'
                            : 'gap-3 px-3'
                        } ${
                          isActive
                            ? 'border border-blue-400/15 bg-blue-500/15 font-semibold text-blue-300 shadow-sm shadow-blue-950/20'
                            : 'border border-transparent text-slate-400 hover:bg-slate-800/70 hover:text-slate-100'
                        }`}
                      >
                        {isActive && (
                          <span className="absolute bottom-2 left-0 top-2 w-[3px] rounded-r-full bg-cyan-400" />
                        )}

                        <Icon
                          size={18}
                          strokeWidth={isActive ? 2.3 : 1.8}
                          className={`shrink-0 transition-colors ${
                            isActive
                              ? 'text-cyan-300'
                              : 'text-slate-500 group-hover:text-slate-200'
                          }`}
                        />

                        {!collapsed && (
                          <span className="min-w-0 flex-1 truncate">
                            {item.label}
                          </span>
                        )}

                        {isActive && !collapsed && (
                          <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-cyan-400" />
                        )}
                      </button>
                    )
                  })}
                </div>
              )}
            </section>
          )
        })}
      </nav>

      {/* Signed-in identity */}
      <div
        className={`shrink-0 border-t border-slate-800/80 ${
          collapsed ? 'flex justify-center p-3' : 'p-4'
        }`}
      >
        {collapsed ? (
          <div
            className="flex h-9 w-9 items-center justify-center rounded-xl border border-cyan-500/20 bg-cyan-500/10 text-xs font-bold text-cyan-300"
            title={`${admin?.user_id || admin?.username || 'User'} · ${admin?.role || ''}`}
          >
            {(admin?.username || admin?.user_id || 'U')
              .slice(0, 1)
              .toUpperCase()}
          </div>
        ) : (
          <>
            <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-500">
              Signed in as
            </p>
            <p className="mt-1.5 truncate text-xs font-semibold text-cyan-300">
              {admin?.user_id || admin?.username || 'User'}
            </p>
            <div className="mt-2 inline-flex rounded-md border border-slate-700/70 bg-slate-800/60 px-2 py-1">
              <p className="text-[9px] font-bold tracking-wide text-slate-400">
                {admin?.role?.replaceAll('_', ' ') || 'USER'}
              </p>
            </div>
          </>
        )}
      </div>
    </aside>
  )
}

export default Sidebar
