import { Bell, Search, Menu } from 'lucide-react'

function Header({ title, onMobileMenu }) {
  return (
    <header className="flex h-20 items-center justify-between border-b border-slate-800 bg-[#0b1424] px-5 md:px-8">
      <div className="flex items-center gap-3">
        <button
          onClick={onMobileMenu}
          className="rounded-lg p-2 text-slate-400 hover:bg-slate-800 lg:hidden"
          aria-label="Open navigation"
        >
          <Menu size={21} />
        </button>

        <div>
          <h2 className="text-lg font-semibold text-white">{title}</h2>
          <p className="text-xs text-slate-500">
            CloudPilot AI / {title}
          </p>
        </div>
      </div>

      <div className="flex items-center gap-3 md:gap-5">
        <div className="hidden items-center gap-2 rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-slate-400 sm:flex">
          <Search size={15} />
          <span>Search coming soon</span>
        </div>

        <button
          className="relative rounded-lg p-2 text-slate-400 hover:bg-slate-800 hover:text-white"
          aria-label="Notifications"
        >
          <Bell size={19} />
          <span className="absolute right-1.5 top-1.5 h-2 w-2 rounded-full bg-cyan-400" />
        </button>

        <div className="hidden items-center gap-2 sm:flex">
          <span className="h-2 w-2 rounded-full bg-green-500" />
          <span className="text-xs text-green-400">Local environment</span>
        </div>
      </div>
    </header>
  )
}

export default Header
