import React, { useEffect, useState } from 'react'
import {
  Activity,
  CheckCircle2,
  Database,
  Clock,
  Link2,
  ArrowRight,
  ShieldCheck,
} from 'lucide-react'
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
} from 'recharts'
import { api } from '../lib/api'
import { StatCard } from '../components/StatCard'
import { Badge } from '../components/Badge'

export function Overview({ onNavigate, onOpenResearch }) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let mounted = true
    api
      .getOverview()
      .then((res) => {
        if (mounted) setData(res)
      })
      .catch((err) => {
        if (mounted) setError(err.message)
      })
      .finally(() => {
        if (mounted) setLoading(false)
      })
    return () => {
      mounted = false
    }
  }, [])

  if (loading) {
    return <div className="p-8 text-sm text-slate-500">Loading platform overview...</div>
  }
  if (error) {
    return (
      <div className="p-8">
        <div className="bg-rose-50 border border-rose-200 text-rose-800 rounded-md p-4 text-sm">
          Unable to load overview metrics: {error}
        </div>
      </div>
    )
  }

  const stats = data?.stats || {}
  const recent = data?.recent_activity || []
  const evalSnap = data?.latest_evaluation
  const chartData = recent
    .slice(0, 8)
    .reverse()
    .map((r, i) => ({
      name: `#${i + 1}`,
      sources: r.source_count || 0,
      duration: Math.round(r.duration_seconds || 0),
    }))

  return (
    <div className="space-y-6">
      {/* KPI Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-5 gap-4">
        <StatCard
          label="Total Investigations"
          value={stats.total_investigations ?? 0}
          sublabel={`${stats.active_investigations ?? 0} active now`}
          icon={Activity}
          accent="navy"
        />
        <StatCard
          label="Completed"
          value={stats.completed_investigations ?? 0}
          sublabel="Dossiers persisted"
          icon={CheckCircle2}
          accent="emerald"
        />
        <StatCard
          label="Documents Indexed"
          value={stats.documents_indexed ?? 0}
          sublabel={`${stats.chunks_indexed ?? 0} vector chunks`}
          icon={Database}
          accent="blue"
        />
        <StatCard
          label="Sources Retrieved"
          value={stats.sources_retrieved ?? 0}
          sublabel="Web, RAG & SQL"
          icon={Link2}
          accent="navy"
        />
        <StatCard
          label="Avg Duration"
          value={`${stats.avg_duration_seconds ?? 0}s`}
          sublabel="End-to-end execution"
          icon={Clock}
          accent="amber"
        />
      </div>

      {/* Main Two-Column Row */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 bg-white rounded-lg border border-slate-200 shadow-card p-5">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h2 className="text-sm font-semibold text-navy-900">
                Sources Retrieved per Investigation
              </h2>
              <p className="text-xs text-slate-500">Recent autonomous research runs</p>
            </div>
            <button
              type="button"
              onClick={() => onNavigate('workspace')}
              className="inline-flex items-center gap-1.5 text-xs font-medium text-brand hover:underline"
            >
              Launch Research <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>
          {chartData.length === 0 ? (
            <div className="h-56 flex flex-col items-center justify-center text-center border border-dashed border-slate-200 rounded-md bg-slate-50/50 p-6">
              <p className="text-sm font-medium text-slate-700">No investigations executed yet</p>
              <p className="mt-1 text-xs text-slate-500 max-w-sm">
                Open the Research Workspace to launch your first autonomous multi-tool investigation.
              </p>
              <button
                type="button"
                onClick={() => onNavigate('workspace')}
                className="mt-4 px-4 py-2 rounded-md bg-brand hover:bg-brand-hover text-white text-xs font-medium transition-colors"
              >
                Start First Investigation
              </button>
            </div>
          ) : (
            <div className="h-60">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis dataKey="name" tick={{ fontSize: 11, fill: '#64748B' }} />
                  <YAxis tick={{ fontSize: 11, fill: '#64748B' }} allowDecimals={false} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#FFFFFF',
                      borderColor: '#CBD5E1',
                      borderRadius: '6px',
                      fontSize: '12px',
                    }}
                  />
                  <Bar dataKey="sources" name="Sources" fill="#0F2744" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        {/* Agent Status + Latest Evaluation Card */}
        <div className="space-y-4">
          <div className="bg-white rounded-lg border border-slate-200 shadow-card p-5">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-navy-900">Agent Execution Status</h2>
              <Badge value={data?.agent_status?.state || 'ready'} />
            </div>
            <dl className="mt-4 space-y-2.5 text-xs">
              <div className="flex justify-between">
                <dt className="text-slate-500">Architecture</dt>
                <dd className="font-medium text-navy-900">Plan-and-Solve + ReAct</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-slate-500">Active Runs</dt>
                <dd className="font-medium text-navy-900 tabular-nums">
                  {data?.agent_status?.active_investigations ?? 0}
                </dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-slate-500">Memory Layers</dt>
                <dd className="font-medium text-navy-900">Working + Episodic</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-slate-500">Enabled Tools</dt>
                <dd className="font-medium text-navy-900">Web · RAG · Read-Only SQL</dd>
              </div>
            </dl>
          </div>

          <div className="bg-white rounded-lg border border-slate-200 shadow-card p-5">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-sm font-semibold text-navy-900 flex items-center gap-1.5">
                <ShieldCheck className="w-4 h-4 text-brand" /> Latest Evaluation
              </h2>
              <button
                type="button"
                onClick={() => onNavigate('evaluation')}
                className="text-xs font-medium text-brand hover:underline"
              >
                Open
              </button>
            </div>
            {evalSnap ? (
              <div className="space-y-2 text-xs">
                <div className="flex justify-between">
                  <span className="text-slate-500">Engine</span>
                  <span className="font-mono text-[11px] text-navy-800">{evalSnap.engine}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Faithfulness</span>
                  <span className="font-semibold text-navy-900 tabular-nums">
                    {Math.round((evalSnap.faithfulness_score || 0) * 100)}%
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Answer Relevance</span>
                  <span className="font-semibold text-navy-900 tabular-nums">
                    {Math.round((evalSnap.answer_relevance_score || 0) * 100)}%
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Overall</span>
                  <span className="font-semibold text-emerald-700 tabular-nums">
                    {Math.round((evalSnap.overall_score || 0) * 100)}%
                  </span>
                </div>
              </div>
            ) : (
              <p className="text-xs text-slate-500">
                No evaluation runs yet. Visit the Evaluation Center to run the benchmark suite.
              </p>
            )}
          </div>
        </div>
      </div>

      {/* Recent Research Activity Table */}
      <div className="bg-white rounded-lg border border-slate-200 shadow-card overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-200 flex items-center justify-between">
          <h2 className="text-sm font-semibold text-navy-900">Recent Research Activity</h2>
          <button
            type="button"
            onClick={() => onNavigate('history')}
            className="text-xs font-medium text-brand hover:underline"
          >
            View All History
          </button>
        </div>
        {recent.length === 0 ? (
          <div className="p-6 text-xs text-slate-500">No recent investigations recorded.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                <tr>
                  <th className="px-5 py-2.5 font-medium">Investigation</th>
                  <th className="px-4 py-2.5 font-medium">Mode</th>
                  <th className="px-4 py-2.5 font-medium">Status</th>
                  <th className="px-4 py-2.5 font-medium">Sources</th>
                  <th className="px-4 py-2.5 font-medium">Duration</th>
                  <th className="px-5 py-2.5 font-medium text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {recent.slice(0, 6).map((item) => (
                  <tr key={item.research_id} className="hover:bg-slate-50/70">
                    <td className="px-5 py-3 font-medium text-navy-900 max-w-md truncate">
                      {item.title}
                    </td>
                    <td className="px-4 py-3 capitalize text-slate-600">{item.mode}</td>
                    <td className="px-4 py-3">
                      <Badge value={item.status} />
                    </td>
                    <td className="px-4 py-3 tabular-nums text-slate-700">{item.source_count}</td>
                    <td className="px-4 py-3 tabular-nums text-slate-700">
                      {item.duration_seconds}s
                    </td>
                    <td className="px-5 py-3 text-right">
                      <button
                        type="button"
                        onClick={() => onOpenResearch(item.research_id)}
                        className="text-brand hover:underline font-medium"
                      >
                        Open
                      </button>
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
