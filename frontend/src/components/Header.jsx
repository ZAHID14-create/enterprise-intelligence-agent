import React from 'react'
import { Menu, AlertTriangle, CheckCircle2 } from 'lucide-react'

const PAGE_TITLES = {
  overview: { title: 'Executive Overview', subtitle: 'Autonomous research activity, knowledge metrics, and agent readiness.' },
  workspace: { title: 'Research Workspace', subtitle: 'Decompose complex research goals and monitor live ReAct execution.' },
  knowledge: { title: 'Knowledge Base', subtitle: 'Ingest PDF, Markdown, and HTML files into ChromaDB for semantic retrieval.' },
  history: { title: 'Research History', subtitle: 'Audit and reopen completed enterprise intelligence dossiers.' },
  evaluation: { title: 'Evaluation Center', subtitle: 'Measure faithfulness, answer relevance, and retrieval grounding.' },
  settings: { title: 'Platform Settings', subtitle: 'Configure providers, search backends, and bounded agent parameters.' },
}

export function Header({ activePage, health, onOpenMobile }) {
  const meta = PAGE_TITLES[activePage] || PAGE_TITLES.overview
  return (
    <header className="h-16 bg-white border-b border-slate-200 px-4 lg:px-8 flex items-center justify-between gap-4 shrink-0">
      <div className="flex items-center gap-3 min-w-0">
        <button
          type="button"
          onClick={onOpenMobile}
          className="lg:hidden p-2 -ml-2 text-slate-600 hover:bg-slate-100 rounded-md"
          aria-label="Open navigation"
        >
          <Menu className="w-5 h-5" />
        </button>
        <div className="min-w-0">
          <h1 className="text-base font-semibold text-navy-900 truncate">{meta.title}</h1>
          <p className="text-xs text-slate-500 hidden sm:block truncate">{meta.subtitle}</p>
        </div>
      </div>

      <div className="flex items-center gap-3 shrink-0">
        {health ? (
          health.llm_configured ? (
            <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-700 text-xs font-medium">
              <CheckCircle2 className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">Agent Ready</span>
            </div>
          ) : (
            <div
              className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-amber-50 border border-amber-200 text-amber-800 text-xs font-medium"
              title="Set GEMINI_API_KEY or OPENAI_API_KEY in .env to run live LLM investigations"
            >
              <AlertTriangle className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">LLM Key Missing</span>
            </div>
          )
        ) : (
          <div className="text-xs text-slate-400">Connecting...</div>
        )}
      </div>
    </header>
  )
}
