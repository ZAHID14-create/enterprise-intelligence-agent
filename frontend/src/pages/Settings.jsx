import React, { useEffect, useState } from 'react'
import { Save, KeyRound, CheckCircle2, XCircle, Loader2 } from 'lucide-react'
import { api } from '../lib/api'

export function SettingsPage({ onUpdated }) {
  const [settings, setSettings] = useState(null)
  const [form, setForm] = useState({})
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [message, setMessage] = useState({ type: '', text: '' })

  useEffect(() => {
    api
      .getSettings()
      .then((res) => {
        setSettings(res)
        setForm({
          llm_provider: res.llm_provider,
          gemini_model: res.gemini_model,
          openai_model: res.openai_model,
          search_provider: res.search_provider,
          max_agent_iterations: res.max_agent_iterations,
          max_execution_seconds: res.max_execution_seconds,
          rag_top_k: res.rag_top_k,
          rag_min_relevance: res.rag_min_relevance,
        })
      })
      .catch((err) => setMessage({ type: 'error', text: err.message }))
      .finally(() => setLoading(false))
  }, [])

  const handleSave = async (e) => {
    e.preventDefault()
    setSaving(true)
    setMessage({ type: '', text: '' })
    try {
      const updated = await api.updateSettings({
        ...form,
        max_agent_iterations: Number(form.max_agent_iterations),
        max_execution_seconds: Number(form.max_execution_seconds),
        rag_top_k: Number(form.rag_top_k),
        rag_min_relevance: Number(form.rag_min_relevance),
      })
      setSettings(updated)
      setMessage({ type: 'success', text: 'Runtime configuration saved.' })
      if (onUpdated) onUpdated()
    } catch (err) {
      setMessage({ type: 'error', text: err.message })
    } finally {
      setSaving(false)
    }
  }

  if (loading) return <div className="p-6 text-xs text-slate-500">Loading settings...</div>

  return (
    <div className="max-w-3xl space-y-6">
      {/* Credential Status Card (Never exposes keys) */}
      <div className="bg-white rounded-lg border border-slate-200 shadow-card p-5 space-y-3">
        <div className="flex items-center gap-2 text-sm font-semibold text-navy-900">
          <KeyRound className="w-4 h-4 text-brand" /> Environment Credential Status
        </div>
        <p className="text-xs text-slate-500">
          API keys are read strictly from backend environment variables (`.env`) and are never
          returned to the browser.
        </p>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-1">
          <KeyStatus label="GEMINI_API_KEY" present={settings?.gemini_key_present} />
          <KeyStatus label="OPENAI_API_KEY" present={settings?.openai_key_present} />
          <KeyStatus label="TAVILY_API_KEY" present={settings?.tavily_key_present} optional />
        </div>
      </div>

      {/* Editable Non-Secret Configuration */}
      <form
        onSubmit={handleSave}
        className="bg-white rounded-lg border border-slate-200 shadow-card p-5 space-y-5"
      >
        <h2 className="text-sm font-semibold text-navy-900">Agent & Pipeline Configuration</h2>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
          <Field label="LLM Provider">
            <select
              value={form.llm_provider || 'gemini'}
              onChange={(e) => setForm({ ...form, llm_provider: e.target.value })}
              className="w-full rounded border border-slate-300 px-3 py-2 bg-white"
            >
              <option value="gemini">Google Gemini</option>
              <option value="openai">OpenAI (or compatible)</option>
            </select>
          </Field>

          <Field label="Search Provider">
            <select
              value={form.search_provider || 'duckduckgo'}
              onChange={(e) => setForm({ ...form, search_provider: e.target.value })}
              className="w-full rounded border border-slate-300 px-3 py-2 bg-white"
            >
              <option value="duckduckgo">DuckDuckGo (No key required)</option>
              <option value="tavily">Tavily API (Key required)</option>
            </select>
          </Field>

          <Field label="Gemini Model">
            <input
              type="text"
              value={form.gemini_model || ''}
              onChange={(e) => setForm({ ...form, gemini_model: e.target.value })}
              className="w-full rounded border border-slate-300 px-3 py-2 font-mono"
            />
          </Field>

          <Field label="OpenAI Model">
            <input
              type="text"
              value={form.openai_model || ''}
              onChange={(e) => setForm({ ...form, openai_model: e.target.value })}
              className="w-full rounded border border-slate-300 px-3 py-2 font-mono"
            />
          </Field>

          <Field label="Max Agent Iterations">
            <input
              type="number"
              min={1}
              max={40}
              value={form.max_agent_iterations ?? 12}
              onChange={(e) => setForm({ ...form, max_agent_iterations: e.target.value })}
              className="w-full rounded border border-slate-300 px-3 py-2 tabular-nums"
            />
          </Field>

          <Field label="Max Execution Time (seconds)">
            <input
              type="number"
              min={15}
              max={1200}
              value={form.max_execution_seconds ?? 300}
              onChange={(e) => setForm({ ...form, max_execution_seconds: e.target.value })}
              className="w-full rounded border border-slate-300 px-3 py-2 tabular-nums"
            />
          </Field>

          <Field label="RAG Top-K Retrieval">
            <input
              type="number"
              min={1}
              max={20}
              value={form.rag_top_k ?? 6}
              onChange={(e) => setForm({ ...form, rag_top_k: e.target.value })}
              className="w-full rounded border border-slate-300 px-3 py-2 tabular-nums"
            />
          </Field>

          <Field label="RAG Min Relevance (0–1)">
            <input
              type="number"
              step="0.05"
              min={0}
              max={1}
              value={form.rag_min_relevance ?? 0.2}
              onChange={(e) => setForm({ ...form, rag_min_relevance: e.target.value })}
              className="w-full rounded border border-slate-300 px-3 py-2 tabular-nums"
            />
          </Field>
        </div>

        {/* Read-only Infra Specs */}
        <div className="pt-4 border-t border-slate-100 grid grid-cols-2 sm:grid-cols-3 gap-3 text-xs">
          <ReadOnly label="Vector Store" value={settings?.vector_store_provider} />
          <ReadOnly label="Embedding Model" value={settings?.embedding_model} />
          <ReadOnly label="Chunking" value={`${settings?.chunk_size} / ${settings?.chunk_overlap} overlap`} />
          <ReadOnly label="SQL Row Cap" value={settings?.sql_max_rows} />
          <ReadOnly label="Max Upload" value={`${settings?.max_upload_mb} MB`} />
          <ReadOnly label="Tool Retries" value={settings?.max_tool_retries} />
        </div>

        {message.text && (
          <div
            className={`rounded-md border px-3.5 py-2.5 text-xs ${
              message.type === 'error'
                ? 'bg-rose-50 border-rose-200 text-rose-800'
                : 'bg-emerald-50 border-emerald-200 text-emerald-800'
            }`}
          >
            {message.text}
          </div>
        )}

        <div className="flex justify-end">
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-2 px-5 py-2 rounded-md bg-navy-900 hover:bg-navy-800 disabled:bg-slate-400 text-white text-xs font-semibold transition-colors"
          >
            {saving ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Save className="w-3.5 h-3.5" />}
            Save Configuration
          </button>
        </div>
      </form>
    </div>
  )
}

function KeyStatus({ label, present, optional = false }) {
  return (
    <div className="rounded-md border border-slate-200 bg-slate-50 px-3 py-2.5 flex items-center justify-between text-xs">
      <div>
        <div className="font-mono text-[11px] font-medium text-navy-900">{label}</div>
        {optional && <div className="text-[10px] text-slate-500">Optional fallback</div>}
      </div>
      {present ? (
        <span className="inline-flex items-center gap-1 text-emerald-700 font-medium">
          <CheckCircle2 className="w-3.5 h-3.5" /> Set
        </span>
      ) : (
        <span className="inline-flex items-center gap-1 text-slate-500 font-medium">
          <XCircle className="w-3.5 h-3.5" /> Unset
        </span>
      )}
    </div>
  )
}

function Field({ label, children }) {
  return (
    <label className="block space-y-1.5">
      <span className="font-medium text-slate-700">{label}</span>
      {children}
    </label>
  )
}

function ReadOnly({ label, value }) {
  return (
    <div className="bg-slate-50 border border-slate-200 rounded px-3 py-2">
      <div className="text-[10px] uppercase tracking-wider text-slate-500">{label}</div>
      <div className="mt-0.5 font-mono text-[11px] font-medium text-navy-900 truncate">
        {value ?? '—'}
      </div>
    </div>
  )
}
