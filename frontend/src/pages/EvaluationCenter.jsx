import React, { useEffect, useState } from 'react'
import { Play, Loader2, ShieldCheck, FileText, Download } from 'lucide-react'
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  Legend,
} from 'recharts'
import { api } from '../lib/api'
import { StatCard } from '../components/StatCard'

export function EvaluationCenter() {
  const [runs, setRuns] = useState([])
  const [selected, setSelected] = useState(null)
  const [running, setRunning] = useState(false)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  const loadRuns = () => {
    setLoading(true)
    api
      .listEvaluations(20)
      .then((res) => {
        const list = res.items || []
        setRuns(list)
        if (list.length && !selected) setSelected(list[0])
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    loadRuns()
  }, [])

  const handleRun = async () => {
    setRunning(true)
    setError('')
    try {
      const result = await api.runEvaluation({ use_ragas_if_available: true })
      setSelected(result)
      setRuns((prev) => [result, ...prev])
    } catch (err) {
      setError(err.message)
    } finally {
      setRunning(false)
    }
  }

  const downloadReport = () => {
    if (!selected) return
    const blob = new Blob([selected.report_markdown || ''], { type: 'text/markdown' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${selected.run_id}_evaluation_report.md`
    a.click()
    URL.revokeObjectURL(url)
  }

  const chartData = (selected?.results || []).map((c) => ({
    name: c.case_id,
    Faithfulness: Math.round((c.faithfulness || 0) * 100),
    Relevance: Math.round((c.answer_relevance || 0) * 100),
    Precision: Math.round((c.context_precision || 0) * 100),
    Recall: Math.round((c.context_recall || 0) * 100),
  }))

  return (
    <div className="space-y-6">
      {/* Control Header */}
      <div className="bg-white rounded-lg border border-slate-200 shadow-card p-5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h2 className="text-sm font-semibold text-navy-900">
            Automated Quality Evaluation Suite
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Executes real faithfulness, answer relevance, context precision, and recall benchmarks.
            Uses Ragas when installed with an LLM API key; otherwise runs transparent local
            embedding/lexical grounding metrics.
          </p>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          {selected && (
            <button
              type="button"
              onClick={downloadReport}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-md border border-slate-300 bg-white hover:bg-slate-50 text-xs font-medium text-slate-700"
            >
              <Download className="w-3.5 h-3.5" /> Report (.md)
            </button>
          )}
          <button
            type="button"
            onClick={handleRun}
            disabled={running}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-md bg-navy-900 hover:bg-navy-800 disabled:bg-slate-400 text-white text-xs font-semibold transition-colors"
          >
            {running ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5" />}
            {running ? 'Running Suite...' : 'Run Evaluation'}
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-md bg-rose-50 border border-rose-200 px-4 py-3 text-xs text-rose-800">
          {error}
        </div>
      )}

      {selected ? (
        <>
          <div className="bg-navy-50 border border-navy-100 rounded-md px-4 py-2.5 text-xs text-navy-900 flex flex-wrap items-center justify-between gap-2">
            <span>
              <strong>Active Run:</strong>{' '}
              <code className="font-mono">{selected.run_id}</code> &middot; Engine:{' '}
              <code className="font-mono">{selected.engine}</code> &middot;{' '}
              {selected.llm_backed ? 'LLM-as-Judge (Ragas)' : 'Local Grounding (Non-LLM)'}
            </span>
            <span className="text-slate-600">{selected.case_count} test cases</span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <StatCard
              label="Faithfulness"
              value={`${Math.round((selected.faithfulness_score || 0) * 100)}%`}
              sublabel="Grounded in context"
              icon={ShieldCheck}
              accent="emerald"
            />
            <StatCard
              label="Answer Relevance"
              value={`${Math.round((selected.answer_relevance_score || 0) * 100)}%`}
              sublabel="Addresses research goal"
              icon={ShieldCheck}
              accent="blue"
            />
            <StatCard
              label="Context Precision"
              value={
                selected.context_precision_score != null
                  ? `${Math.round(selected.context_precision_score * 100)}%`
                  : 'N/A'
              }
              sublabel="Retrieval signal-to-noise"
              icon={FileText}
              accent="navy"
            />
            <StatCard
              label="Context Recall"
              value={
                selected.context_recall_score != null
                  ? `${Math.round(selected.context_recall_score * 100)}%`
                  : 'N/A'
              }
              sublabel="Coverage of expected facts"
              icon={FileText}
              accent="amber"
            />
          </div>

          <div className="bg-white rounded-lg border border-slate-200 shadow-card p-5">
            <h3 className="text-sm font-semibold text-navy-900 mb-4">Per-Case Metric Breakdown (%)</h3>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData} margin={{ top: 8, right: 16, left: -12, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis dataKey="name" tick={{ fontSize: 11, fill: '#64748B' }} />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: '#64748B' }} />
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: '12px' }} />
                  <Bar dataKey="Faithfulness" fill="#0F2744" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="Relevance" fill="#1D4E89" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="Precision" fill="#059669" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="Recall" fill="#D97706" radius={[3, 3, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="bg-white rounded-lg border border-slate-200 shadow-card overflow-hidden">
            <div className="px-5 py-4 border-b border-slate-200">
              <h3 className="text-sm font-semibold text-navy-900">Evaluation Test Results</h3>
              <p className="text-xs text-slate-500 mt-0.5">{selected.summary}</p>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                  <tr>
                    <th className="px-4 py-2.5 font-medium">Case</th>
                    <th className="px-4 py-2.5 font-medium">Question</th>
                    <th className="px-4 py-2.5 font-medium">Faithfulness</th>
                    <th className="px-4 py-2.5 font-medium">Relevance</th>
                    <th className="px-4 py-2.5 font-medium">Precision</th>
                    <th className="px-4 py-2.5 font-medium">Recall</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200">
                  {selected.results.map((c) => (
                    <tr key={c.case_id}>
                      <td className="px-4 py-3 font-mono font-medium text-navy-900">{c.case_id}</td>
                      <td className="px-4 py-3 text-slate-700 max-w-md">
                        <div>{c.question}</div>
                        <div className="text-[10px] text-slate-400 mt-0.5 capitalize">{c.category}</div>
                      </td>
                      <td className="px-4 py-3 tabular-nums font-medium">
                        {Math.round(c.faithfulness * 100)}%
                      </td>
                      <td className="px-4 py-3 tabular-nums font-medium">
                        {Math.round(c.answer_relevance * 100)}%
                      </td>
                      <td className="px-4 py-3 tabular-nums">
                        {c.context_precision != null ? `${Math.round(c.context_precision * 100)}%` : '—'}
                      </td>
                      <td className="px-4 py-3 tabular-nums">
                        {c.context_recall != null ? `${Math.round(c.context_recall * 100)}%` : '—'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      ) : (
        !loading && (
          <div className="bg-white rounded-lg border border-dashed border-slate-300 p-10 text-center text-xs text-slate-500">
            No evaluation runs recorded yet. Click <strong>Run Evaluation</strong> above to execute
            the benchmark suite and generate real metrics.
          </div>
        )
      )}

      {/* History list */}
      {runs.length > 1 && (
        <div className="bg-white rounded-lg border border-slate-200 shadow-card p-5">
          <h3 className="text-sm font-semibold text-navy-900 mb-3">Evaluation History</h3>
          <div className="divide-y divide-slate-100 text-xs">
            {runs.map((r) => (
              <button
                key={r.run_id}
                type="button"
                onClick={() => setSelected(r)}
                className="w-full py-2.5 flex items-center justify-between hover:bg-slate-50 px-2 rounded text-left"
              >
                <div>
                  <span className="font-mono font-medium text-navy-900">{r.run_id}</span>
                  <span className="ml-2 text-slate-500">{r.engine}</span>
                </div>
                <div className="tabular-nums font-semibold text-navy-900">
                  Overall {Math.round((r.overall_score || 0) * 100)}%
                </div>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
