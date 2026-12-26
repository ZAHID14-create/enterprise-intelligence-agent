import React from 'react'

export function StatCard({ label, value, sublabel, icon: Icon, accent = 'navy' }) {
  const accentMap = {
    navy: 'bg-navy-50 text-navy-800 border-navy-100',
    blue: 'bg-brand-light text-brand border-blue-100',
    emerald: 'bg-emerald-50 text-emerald-700 border-emerald-100',
    amber: 'bg-amber-50 text-amber-700 border-amber-100',
  }
  return (
    <div className="bg-white rounded-lg border border-slate-200 shadow-card p-5 flex items-start justify-between gap-4">
      <div className="min-w-0">
        <p className="text-xs font-medium uppercase tracking-wider text-slate-500">{label}</p>
        <p className="mt-2 text-2xl font-semibold text-navy-900 tabular-nums tracking-tight">
          {value}
        </p>
        {sublabel && <p className="mt-1 text-xs text-slate-500 truncate">{sublabel}</p>}
      </div>
      {Icon && (
        <div className={`p-2.5 rounded-md border shrink-0 ${accentMap[accent] || accentMap.navy}`}>
          <Icon className="w-4 h-4" />
        </div>
      )}
    </div>
  )
}
