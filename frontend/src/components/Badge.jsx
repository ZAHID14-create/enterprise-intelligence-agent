import React from 'react'

const STYLES = {
  completed: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  indexed: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  verified: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  ready: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  high: 'bg-rose-50 text-rose-700 border-rose-200',
  failed: 'bg-rose-50 text-rose-700 border-rose-200',
  unsupported: 'bg-rose-50 text-rose-700 border-rose-200',
  cancelled: 'bg-slate-100 text-slate-600 border-slate-200',
  pending: 'bg-slate-100 text-slate-600 border-slate-200',
  low: 'bg-slate-100 text-slate-600 border-slate-200',
  running: 'bg-blue-50 text-blue-700 border-blue-200',
  planning: 'bg-blue-50 text-blue-700 border-blue-200',
  executing: 'bg-blue-50 text-blue-700 border-blue-200',
  verifying: 'bg-indigo-50 text-indigo-700 border-indigo-200',
  synthesizing: 'bg-indigo-50 text-indigo-700 border-indigo-200',
  processing: 'bg-blue-50 text-blue-700 border-blue-200',
  medium: 'bg-amber-50 text-amber-700 border-amber-200',
  partially_supported: 'bg-amber-50 text-amber-700 border-amber-200',
  conflicting: 'bg-orange-50 text-orange-700 border-orange-200',
}

export function Badge({ value, label, className = '' }) {
  const key = String(value || '').toLowerCase()
  const style = STYLES[key] || 'bg-slate-100 text-slate-700 border-slate-200'
  const text = label || String(value || '').replace(/_/g, ' ')
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 text-[11px] font-medium capitalize rounded border whitespace-nowrap ${style} ${className}`}
    >
      {text}
    </span>
  )
}
