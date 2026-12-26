import React, { useEffect, useRef, useState } from 'react'
import {
  Play,
  Square,
  Globe,
  Database,
  FileText,
  History,
  CheckCircle2,
  Circle,
  Loader2,
  AlertCircle,
  ChevronRight,
} from 'lucide-react'
import { api, subscribeResearchStream } from '../lib/api'
import { Badge } from '../components/Badge'
import { DossierViewer } from '../components/DossierViewer'

const SAMPLE_GOALS = [
  'Analyze the top three European fintech API providers, comparing their pricing models, security certifications, regulatory compliance, and enterprise integration capabilities.',
  'Assess our internal fintech vendor contracts for uptime SLA performance, open risk flags, and DORA readiness gaps.',
  'Compare open banking PISP/AISP compliance requirements across PSD2, GDPR, and UK FCA frameworks for enterprise deployment.',
]

export function ResearchWorkspace({ selectedResearchId, onClearSelected, health }) {
  const [goal, setGoal] = useState('')
  const [mode, setMode] = useState('standard')
  const [maxIterations, setMaxIterations] = useState(12)
  const [useEpisodic, setUseEpisodic] = useState(true)

  const [researchId, setResearchId] = useState(null)
  const [status, setStatus] = useState('idle')
  const [plan, setPlan] = useState(null)
  const [events, setEvents] = useState([])
  const [sources, setSources] = useState([])
  const [report, setReport] = useState(null)
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const streamCleanupRef = useRef(null)

  const stopStream = () => {
    if (streamCleanupRef.current) {
      streamCleanupRef.current()
      streamCleanupRef.current = null
    }
  }

  useEffect(() => {
    return () => stopStream()
  }, [])

  // Load previously selected research investigation from History or Overview
  useEffect(() => {
    if (!selectedResearchId) return
    stopStream()
    setError('')
    api
      .getResearch(selectedResearchId)
      .then((detail) => {
        setResearchId(detail.research_id)
        setGoal(detail.goal)
        setMode(detail.mode || 'standard')
        setStatus(detail.status)
        setPlan(detail.plan)
        setEvents(detail.events || [])
        setSources(detail.sources || [])
        setReport(detail.report)
        if (detail.error_message) setError(detail.error_message)
        if (
          ['pending', 'planning', 'executing', 'verifying', 'synthesizing'].includes(detail.status)
        ) {
          attachStream(detail.research_id)
        }
      })
      .catch((err) => setError(err.message))
      .finally(() => {
        if (onClearSelected) onClearSelected()
      })
  }, [selectedResearchId])

  const attachStream = (id) => {
    stopStream()
    streamCleanupRef.current = subscribeResearchStream(
      id,
      (eventType, payload) => {
        setEvents((prev) => [...prev, payload])
        const data = payload.data || {}
        if (eventType === 'plan_created') {
          setStatus('executing')
          setPlan(data.plan || null)
        } else if (eventType === 'task_started') {
          setPlan((prev) =>
            prev
              ? {
                  ...prev,
                  tasks: prev.tasks.map((t) =>
                    t.task_id === data.task_id ? { ...t, status: 'running' } : t
                  ),
                }
              : prev
          )
        } else if (eventType === 'task_completed') {
          setPlan((prev) =>
            prev
              ? {
                  ...prev,
                  tasks: prev.tasks.map((t) =>
                    t.task_id === data.task_id
                      ? { ...t, status: data.status || 'completed', summary: data.summary }
                      : t
                  ),
                }
              : prev
          )
        } else if (eventType === 'verification_completed') {
          setStatus('synthesizing')
        } else if (eventType === 'research_completed') {
          setStatus('completed')
          api.getResearch(id).then((detail) => {
            setPlan(detail.plan)
            setSources(detail.sources || [])
            setReport(detail.report)
          })
        } else if (eventType === 'research_failed') {
          setStatus(data.status || 'failed')
          setError(data.error || 'Research execution failed.')
          api.getResearch(id).then((detail) => {
            setSources(detail.sources || [])
          })
        }
      },
      () => {
        // transient SSE disconnect handled gracefully
      },
      () => {
        api
          .getResearch(id)
          .then((detail) => {
            setStatus(detail.status)
            if (detail.plan) setPlan(detail.plan)
            if (detail.sources) setSources(detail.sources)
            if (detail.report) setReport(detail.report)
          })
          .catch(() => {})
      }
    )
  }

  const handleStart = async (e) => {
    e.preventDefault()
    if (goal.trim().length < 10) {
      setError('Please enter a research goal of at least 10 characters.')
      return
    }
    setError('')
    setSubmitting(true)
    setPlan(null)
    setEvents([])
    setSources([])
    setReport(null)
    stopStream()

    try {
      const res = await api.startResearch({
        goal: goal.trim(),
        mode,
        max_iterations: Number(maxIterations),
        use_episodic_memory: useEpisodic,
      })
      setResearchId(res.research_id)
      setStatus('planning')
      attachStream(res.research_id)
    } catch (err) {
      setStatus('failed')
      setError(err.message)
    } finally {
      setSubmitting(false)
    }
  }

  const handleCancel = async () => {
    if (!researchId) return
    try {
      await api.cancelResearch(researchId)
    } catch (err) {
      setError(err.message)
    }
  }

  const isRunning = ['pending', 'planning', 'executing', 'verifying', 'synthesizing'].includes(
    status
  )
  const toolEvents = events.filter((e) =>
    ['tool_selected', 'tool_completed', 'observation_received', 'verification_completed'].includes(
      e.event
    )
  )

  return (
    <div className="space-y-6">
      {/* LLM Credential Banner if missing */}
      {health && !health.llm_configured && (
        <div className="bg-amber-50 border border-amber-200 rounded-lg px-4 py-3 flex items-start gap-3 text-xs text-amber-900">
          <AlertCircle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
          <div>
            <span className="font-semibold">LLM API Key Required for Live Execution:</span> Set{' '}
            <code className="font-mono bg-amber-100 px-1 rounded">GEMINI_API_KEY</code> or{' '}
            <code className="font-mono bg-amber-100 px-1 rounded">OPENAI_API_KEY</code> in your
            backend <code className="font-mono bg-amber-100 px-1 rounded">.env</code> file and
            restart the server to run live autonomous investigations.
          </div>
        </div>
      )}

      {/* Goal Input Card */}
      <form
        onSubmit={handleStart}
        className="bg-white rounded-lg border border-slate-200 shadow-card p-5 space-y-4"
      >
        <div className="flex items-center justify-between">
          <label
            htmlFor="research-goal-input"
            className="text-sm font-semibold text-navy-900"
          >
            Enterprise Research Objective
          </label>
          {status !== 'idle' && <Badge value={status} />}
        </div>

        <textarea
          id="research-goal-input"
          rows={3}
          value={goal}
          onChange={(e) => setGoal(e.target.value)}
          disabled={isRunning}
          placeholder="Describe a complex research goal to investigate autonomously across live web sources, internal documents, and enterprise SQLite analytics..."
          className="w-full rounded-md border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-brand focus:ring-1 focus:ring-brand disabled:bg-slate-50"
        />

        {/* Sample Goals */}
        <div className="flex flex-wrap gap-2">
          <span className="text-[11px] font-medium text-slate-500 self-center mr-1">
            Examples:
          </span>
          {SAMPLE_GOALS.map((sample, i) => (
            <button
              key={i}
              type="button"
              disabled={isRunning}
              onClick={() => setGoal(sample)}
              className="text-[11px] px-2.5 py-1 rounded border border-slate-200 bg-slate-50 hover:bg-navy-50 hover:border-navy-200 text-slate-700 truncate max-w-xs transition-colors"
              title={sample}
            >
              {sample.slice(0, 52)}...
            </button>
          ))}
        </div>

        {/* Controls */}
        <div className="pt-2 border-t border-slate-100 flex flex-wrap items-center justify-between gap-4">
          <div className="flex flex-wrap items-center gap-4 text-xs">
            <div className="flex items-center gap-2">
              <span className="text-slate-500 font-medium">Mode:</span>
              <select
                value={mode}
                onChange={(e) => setMode(e.target.value)}
                disabled={isRunning}
                className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-navy-900"
              >
                <option value="quick">Quick (3 tasks)</option>
                <option value="standard">Standard (4–5 tasks)</option>
                <option value="deep">Deep Analysis (6–7 tasks)</option>
              </select>
            </div>

            <div className="flex items-center gap-2">
              <span className="text-slate-500 font-medium">Max Iterations:</span>
              <input
                type="number"
                min={2}
                max={30}
                value={maxIterations}
                onChange={(e) => setMaxIterations(e.target.value)}
                disabled={isRunning}
                className="w-16 rounded border border-slate-300 px-2 py-1 text-xs tabular-nums"
              />
            </div>

            <label className="inline-flex items-center gap-1.5 text-slate-600 cursor-pointer">
              <input
                type="checkbox"
                checked={useEpisodic}
                onChange={(e) => setUseEpisodic(e.target.checked)}
                disabled={isRunning}
                className="rounded border-slate-300 text-brand focus:ring-brand"
              />
              Use Episodic Memory
            </label>
          </div>

          <div className="flex items-center gap-2">
            {isRunning && (
              <button
                type="button"
                onClick={handleCancel}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-md border border-rose-300 bg-rose-50 hover:bg-rose-100 text-rose-700 text-xs font-semibold transition-colors"
              >
                <Square className="w-3.5 h-3.5" /> Cancel
              </button>
            )}
            <button
              type="submit"
              disabled={isRunning || submitting}
              className="inline-flex items-center gap-2 px-5 py-2 rounded-md bg-navy-900 hover:bg-navy-800 disabled:bg-slate-400 text-white text-xs font-semibold transition-colors"
            >
              {isRunning || submitting ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <Play className="w-3.5 h-3.5" />
              )}
              {isRunning ? 'Investigating...' : 'Run Research Agent'}
            </button>
          </div>
        </div>

        {error && (
          <div className="rounded-md bg-rose-50 border border-rose-200 px-3.5 py-2.5 text-xs text-rose-800">
            {error}
          </div>
        )}
      </form>

      {/* Live Execution Grid: Plan + Tool Activity */}
      {(plan || events.length > 0 || isRunning) && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* Generated Investigation Plan */}
          <div className="bg-white rounded-lg border border-slate-200 shadow-card p-5">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-sm font-semibold text-navy-900">
                Investigation Plan {plan?.tasks?.length ? `(${plan.tasks.length} Tasks)` : ''}
              </h2>
              {isRunning && (
                <span className="text-[11px] text-brand flex items-center gap-1 font-medium">
                  <Loader2 className="w-3 h-3 animate-spin" /> Active
                </span>
              )}
            </div>
            {!plan ? (
              <div className="py-8 text-center text-xs text-slate-500">
                Decomposing research goal into structured subtasks...
              </div>
            ) : (
              <div className="space-y-2.5">
                <div className="text-xs text-slate-600 pb-2 border-b border-slate-100">
                  {plan.objective_summary}
                </div>
                {plan.tasks.map((task) => (
                  <div
                    key={task.task_id}
                    className="p-3 rounded-md border border-slate-200 bg-slate-50/70 space-y-1.5"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="flex items-center gap-2 text-xs font-semibold text-navy-900">
                        {task.status === 'completed' ? (
                          <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                        ) : task.status === 'running' ? (
                          <Loader2 className="w-4 h-4 text-brand animate-spin shrink-0" />
                        ) : task.status === 'failed' ? (
                          <AlertCircle className="w-4 h-4 text-rose-600 shrink-0" />
                        ) : (
                          <Circle className="w-4 h-4 text-slate-400 shrink-0" />
                        )}
                        <span>
                          {task.task_id}: {task.title}
                        </span>
                      </div>
                      <Badge value={task.priority} />
                    </div>
                    <p className="text-xs text-slate-600 pl-6">{task.description}</p>
                    <div className="flex flex-wrap items-center gap-1.5 pl-6 pt-0.5">
                      {(task.recommended_tools || []).map((tool) => (
                        <span
                          key={tool}
                          className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-white border border-slate-200 text-slate-600"
                        >
                          {tool}
                        </span>
                      ))}
                      {task.summary && (
                        <span className="text-[11px] text-emerald-700 ml-1">
                          — {task.summary}
                        </span>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Live Tool Activity Feed */}
          <div className="bg-white rounded-lg border border-slate-200 shadow-card p-5 flex flex-col">
            <h2 className="text-sm font-semibold text-navy-900 mb-3">
              Live Tool & Verification Activity
            </h2>
            <div className="flex-1 max-h-96 overflow-y-auto space-y-2 pr-1">
              {toolEvents.length === 0 ? (
                <div className="py-8 text-center text-xs text-slate-500">
                  Waiting for tool execution events...
                </div>
              ) : (
                toolEvents.map((evt, idx) => {
                  const d = evt.data || {}
                  return (
                    <div
                      key={idx}
                      className="p-2.5 rounded border border-slate-200 bg-slate-50 text-xs flex items-start gap-2.5"
                    >
                      <ChevronRight className="w-3.5 h-3.5 text-brand shrink-0 mt-0.5" />
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-navy-900 capitalize">
                            {evt.event.replace(/_/g, ' ')}
                            {d.tool ? ` · ${d.tool}` : ''}
                          </span>
                          {d.latency_ms != null && (
                            <span className="text-[10px] text-slate-500 tabular-nums">
                              {d.latency_ms}ms
                            </span>
                          )}
                        </div>
                        <p className="text-slate-600 mt-0.5 break-words">
                          {d.summary || d.query || (d.total_claims != null ? `${d.verified_claims}/${d.total_claims} claims verified` : '')}
                        </p>
                      </div>
                    </div>
                  )
                })
              )}
            </div>
          </div>
        </div>
      )}

      {/* Collected Sources Panel (when report not rendered yet) */}
      {sources.length > 0 && !report && (
        <div className="bg-white rounded-lg border border-slate-200 shadow-card p-5">
          <h2 className="text-sm font-semibold text-navy-900 mb-3">
            Collected Evidence Sources ({sources.length})
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {sources.slice(0, 10).map((s) => (
              <div
                key={s.source_id}
                className="p-3 rounded border border-slate-200 bg-slate-50 text-xs space-y-1"
              >
                <div className="flex items-center gap-1.5 font-medium text-navy-900">
                  {s.source_type === 'web' && <Globe className="w-3.5 h-3.5 text-brand" />}
                  {s.source_type === 'document' && <FileText className="w-3.5 h-3.5 text-emerald-700" />}
                  {s.source_type === 'sql' && <Database className="w-3.5 h-3.5 text-indigo-700" />}
                  {s.source_type === 'episodic_memory' && <History className="w-3.5 h-3.5 text-amber-700" />}
                  <span className="truncate">
                    [{s.source_id}] {s.title}
                  </span>
                </div>
                <p className="text-slate-600 line-clamp-2">{s.snippet}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Final Intelligence Dossier */}
      {report && <DossierViewer researchId={researchId} dossier={report} />}
    </div>
  )
}
