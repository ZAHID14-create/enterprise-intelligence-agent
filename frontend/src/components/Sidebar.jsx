import React from 'react'
import {
  LayoutDashboard,
  SearchCode,
  Database,
  History,
  ShieldCheck,
  Settings,
  Compass,
  X,
} from 'lucide-react'

const NAV_ITEMS = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard },
  { id: 'workspace', label: 'Research Workspace', icon: SearchCode },
  { id: 'knowledge', label: 'Knowledge Base', icon: Database },
  { id: 'history', label: 'Research History', icon: History },
  { id: 'evaluation', label: 'Evaluation Center', icon: ShieldCheck },
  { id: 'settings', label: 'Settings', icon: Settings },
]

export function Sidebar({ activePage, onNavigate, health, mobileOpen, onCloseMobile }) {
  const content = (
    <aside className="flex flex-col h-full w-64 bg-navy-900 text-slate-200 border-r border-navy-800 select-none">
      {/* Brand Header */}
      <div className="h-16 px-5 flex items-center justify-between border-b border-navy-800">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded bg-brand flex items-center justify-center text-white shrink-0">
            <Compass className="w-4 h-4" />
          </div>
          <div className="leading-tight">
            <div className="text-sm font-semibold text-white tracking-tight">EIA Platform</div>
            <div className="text-[10px] uppercase tracking-widest text-navy-300">
              Enterprise Intel
            </div>
          </div>
        </div>
        <button
          type="button"
          onClick={onCloseMobile}
          className="lg:hidden p-1 text-navy-300 hover:text-white rounded"
          aria-label="Close navigation"
        >
          <X className="w-5 h-5" />
        </button>
      </div>

      {/* Navigation */}
      <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto" aria-label="Main navigation">
        {NAV_ITEMS.map(({ id, label, icon: Icon }) => {
          const active = activePage === id
          return (
            <button
              key={id}
              type="button"
              onClick={() => {
                onNavigate(id)
                onCloseMobile()
              }}
              className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-md text-sm font-medium transition-colors ${
                active
                  ? 'bg-navy-800 text-white border-l-2 border-blue-400 pl-[10px]'
                  : 'text-navy-200 hover:bg-navy-800/60 hover:text-white'
              }`}
            >
              <Icon className={`w-4 h-4 shrink-0 ${active ? 'text-blue-300' : 'text-navy-400'}`} />
              <span>{label}</span>
            </button>
          )
        })}
      </nav>

      {/* Live System Status Footer */}
      <div className="p-4 border-t border-navy-800 text-xs space-y-2">
        <div className="flex items-center justify-between text-navy-300">
          <span>LLM Engine</span>
          <span className="flex items-center gap-1.5 font-medium text-slate-100">
            <span
              className={`w-1.5 h-1.5 rounded-full ${
                health?.llm_configured ? 'bg-emerald-400' : 'bg-amber-400'
              }`}
            />
            {health?.llm_provider ? health.llm_provider.toUpperCase() : '—'}
          </span>
        </div>
        <div className="flex items-center justify-between text-navy-300">
          <span>Search Tool</span>
          <span className="font-medium text-slate-100 capitalize">
            {health?.search_provider || 'duckduckgo'}
          </span>
        </div>
        <div className="flex items-center justify-between text-navy-300">
          <span>Vector Store</span>
          <span className="font-medium text-slate-100">ChromaDB</span>
        </div>
      </div>
    </aside>
  )

  return (
    <>
      <div className="hidden lg:flex lg:shrink-0">{content}</div>
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="fixed inset-0 bg-navy-950/50" onClick={onCloseMobile} />
          <div className="relative z-10 flex">{content}</div>
        </div>
      )}
    </>
  )
}
