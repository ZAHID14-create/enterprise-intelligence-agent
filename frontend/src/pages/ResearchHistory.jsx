import React, { useEffect, useState } from 'react'
import { ExternalLink, FileDown, Search } from 'lucide-react'
import { api } from '../lib/api'
import { Badge } from '../components/Badge'

export function ResearchHistory({ onOpenResearch }) {
  const [items, setItems] = useState([])
  const [filter, setFilter] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    api
      .getHistory(100)
      .then((res) => setItems(res.items || []))
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false))
  }, [])

  const filtered = items.filter(
    (item) =>
      item.title.toLowerCase().includes(filter.toLowerCase()) ||
      item.goal.toLowerCase().includes(filter.toLowerCase()) ||
      item.status.toLowerCase().includes(filter.toLowerCase())
  )

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div className="relative w-full sm:w-80">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            placeholder="Filter by topic or status..."
            className="w-full rounded-md border border-slate-300 bg-white pl-9 pr-3 py-2 text-xs focus:border-brand focus:ring-1 focus:ring-brand"
          />
        </div>
        <div className="text-xs text-slate-500">{filtered.length} investigation(s)</div>
      </div>

      {error && (
        <div className="rounded-md bg-rose-50 border border-rose-200 px-4 py-3 text-xs text-rose-800">
          {error}
        </div>
      )}

      <div className="bg-white rounded-lg border border-slate-200 shadow-card overflow-hidden">
        {loading ? (
          <div className="p-6 text-xs text-slate-500">Loading research history...</div>
        ) : filtered.length === 0 ? (
          <div className="p-6 text-xs text-slate-500">No matching research investigations found.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                <tr>
                  <th className="px-5 py-3 font-medium">Research Topic</th>
                  <th className="px-4 py-3 font-medium">Date</th>
                  <th className="px-4 py-3 font-medium">Status</th>
                  <th className="px-4 py-3 font-medium">Sources</th>
                  <th className="px-4 py-3 font-medium">Duration</th>
                  <th className="px-5 py-3 font-medium text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {filtered.map((item) => (
                  <tr key={item.research_id} className="hover:bg-slate-50/70">
                    <td className="px-5 py-3 max-w-md">
                      <div className="font-medium text-navy-900 truncate">{item.title}</div>
                      <div className="text-[11px] text-slate-500 truncate">{item.goal}</div>
                    </td>
                    <td className="px-4 py-3 text-slate-600 whitespace-nowrap">
                      {new Date(item.created_at).toLocaleString()}
                    </td>
                    <td className="px-4 py-3">
                      <Badge value={item.status} />
                    </td>
                    <td className="px-4 py-3 tabular-nums text-slate-700">{item.source_count}</td>
                    <td className="px-4 py-3 tabular-nums text-slate-700">
                      {item.duration_seconds}s
                    </td>
                    <td className="px-5 py-3 text-right whitespace-nowrap space-x-3">
                      <button
                        type="button"
                        onClick={() => onOpenResearch(item.research_id)}
                        className="inline-flex items-center gap-1 text-brand hover:underline font-medium"
                      >
                        <ExternalLink className="w-3.5 h-3.5" /> Reopen
                      </button>
                      {item.has_report && (
                        <a
                          href={api.getPdfExportUrl(item.research_id)}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 text-slate-600 hover:text-navy-900 font-medium"
                        >
                          <FileDown className="w-3.5 h-3.5" /> PDF
                        </a>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}
