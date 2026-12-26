import React, { useState } from 'react'
import {
  Copy,
  Check,
  FileDown,
  ExternalLink,
  FileText,
  Database,
  History,
  AlertCircle,
} from 'lucide-react'
import { api } from '../lib/api'
import { Badge } from './Badge'

function renderWithCitations(text, referencesMap, onSelectSource) {
  if (!text) return null
  const parts = String(text).split(/(\[Source\s+\d+\])/g)
  return parts.map((part, idx) => {
    const match = part.match(/^\[Source\s+(\d+)\]$/)
    if (!match) return <React.Fragment key={idx}>{part}</React.Fragment>
    const key = `Source ${match[1]}`
    const ref = referencesMap[key]
    if (!ref) return <React.Fragment key={idx}>{part}</React.Fragment>
    return (
      <button
        key={idx}
        type="button"
        onClick={() => onSelectSource(key)}
        className="inline-flex items-center mx-0.5 px-1.5 py-0.2 rounded bg-brand-light text-brand hover:bg-blue-100 text-[11px] font-medium border border-blue-200 transition-colors align-baseline"
        title={ref.title}
      >
        {key}
      </button>
    )
  })
}

export function DossierViewer({ researchId, dossier }) {
  const [copied, setCopied] = useState(false)
  const [highlightedSource, setHighlightedSource] = useState(null)

  if (!dossier) return null

  const referencesMap = {}
  for (const ref of dossier.references || []) {
    referencesMap[ref.source_id] = ref
  }

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(dossier.markdown || dossier.executive_summary || '')
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    } catch {
      // clipboard blocked
    }
  }

  const handleSelectSource = (sourceId) => {
    setHighlightedSource(sourceId)
    const el = document.getElementById(`ref-${sourceId.replace(/\s+/g, '-')}`)
    if (el) el.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }

  return (
    <div className="bg-white rounded-lg border border-slate-200 shadow-card overflow-hidden">
      {/* Header Toolbar */}
      <div className="bg-navy-900 text-white px-6 py-5 flex flex-col sm:flex-row sm:items-start sm:justify-between gap-4">
        <div className="min-w-0">
          <div className="text-[11px] font-medium uppercase tracking-widest text-navy-300">
            Intelligence Dossier
          </div>
          <h2 className="mt-1 text-xl font-semibold tracking-tight leading-snug">
            {dossier.title}
          </h2>
          <div className="mt-2 flex flex-wrap items-center gap-3 text-xs text-navy-200">
            <span>{(dossier.references || []).length} verified source(s)</span>
            <span>&middot;</span>
            <span>{(dossier.claims || []).length} audited claim(s)</span>
            {dossier.execution_metadata?.duration_seconds != null && (
              <>
                <span>&middot;</span>
                <span>{dossier.execution_metadata.duration_seconds}s execution</span>
              </>
            )}
          </div>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={handleCopy}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-navy-800 hover:bg-navy-700 border border-navy-700 text-xs font-medium text-white transition-colors"
          >
            {copied ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
            {copied ? 'Copied' : 'Copy Markdown'}
          </button>
          {researchId && (
            <a
              href={api.getPdfExportUrl(researchId)}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-brand hover:bg-brand-hover text-xs font-medium text-white transition-colors"
            >
              <FileDown className="w-3.5 h-3.5" />
              Export PDF
            </a>
          )}
        </div>
      </div>

      {/* Body Sections */}
      <div className="p-6 space-y-8 text-sm text-slate-700 leading-relaxed">
        <Section title="1. Executive Summary">
          <p className="text-slate-800 bg-navy-50/70 border border-navy-100 rounded-md p-4">
            {renderWithCitations(dossier.executive_summary, referencesMap, handleSelectSource)}
          </p>
        </Section>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <Section title="2. Research Objective">
            <p>{dossier.research_objective}</p>
          </Section>
          <Section title="3. Investigation Methodology">
            <p>{dossier.investigation_methodology}</p>
          </Section>
        </div>

        <Section title="4. Key Findings">
          <BulletList items={dossier.key_findings} referencesMap={referencesMap} onSelectSource={handleSelectSource} />
        </Section>

        <Section title="5. Detailed Analysis">
          <div className="whitespace-pre-line">
            {renderWithCitations(dossier.detailed_analysis, referencesMap, handleSelectSource)}
          </div>
        </Section>

        {(dossier.comparative_tables || []).length > 0 && (
          <Section title="6. Comparative Analysis Tables">
            <div className="space-y-4">
              {dossier.comparative_tables.map((tbl, i) => (
                <div key={i} className="border border-slate-200 rounded-md overflow-hidden">
                  <div className="bg-slate-50 px-4 py-2 text-xs font-semibold text-navy-900 border-b border-slate-200">
                    {tbl.title}
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full text-xs text-left">
                      <thead className="bg-navy-800 text-white">
                        <tr>
                          {tbl.columns.map((col, ci) => (
                            <th key={ci} className="px-4 py-2.5 font-medium whitespace-nowrap">
                              {col}
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-200">
                        {tbl.rows.map((row, ri) => (
                          <tr key={ri} className={ri % 2 === 1 ? 'bg-slate-50/70' : 'bg-white'}>
                            <td className="px-4 py-2.5 font-medium text-navy-900">{row.entity}</td>
                            {tbl.columns.slice(1).map((col, ci) => (
                              <td key={ci} className="px-4 py-2.5 text-slate-700">
                                {row.attributes?.[col] || '—'}
                              </td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              ))}
            </div>
          </Section>
        )}

        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <Section title="7. Pricing Analysis">
            <p>{renderWithCitations(dossier.pricing_analysis, referencesMap, handleSelectSource)}</p>
          </Section>
          <Section title="8. Security & Compliance Analysis">
            <p>{renderWithCitations(dossier.security_compliance_analysis, referencesMap, handleSelectSource)}</p>
          </Section>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <Section title="9. Risks & Limitations">
            <BulletList items={dossier.risks_and_limitations} referencesMap={referencesMap} onSelectSource={handleSelectSource} empty="None documented." />
          </Section>
          <Section title="10. Conflicting Information">
            <BulletList items={dossier.conflicting_information} referencesMap={referencesMap} onSelectSource={handleSelectSource} empty="No material conflicts detected." />
          </Section>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <Section title="11. Verified Conclusions">
            <BulletList items={dossier.verified_conclusions} referencesMap={referencesMap} onSelectSource={handleSelectSource} />
          </Section>
          <Section title="12. Unverified or Missing Information">
            <BulletList items={dossier.unverified_or_missing} referencesMap={referencesMap} onSelectSource={handleSelectSource} empty="No major gaps identified." />
          </Section>
        </div>

        {/* Claim Verification Audit */}
        {(dossier.claims || []).length > 0 && (
          <Section title="13. Claim Verification Audit">
            <div className="overflow-x-auto border border-slate-200 rounded-md">
              <table className="w-full text-xs text-left">
                <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                  <tr>
                    <th className="px-3 py-2 font-medium">Claim</th>
                    <th className="px-3 py-2 font-medium">Status</th>
                    <th className="px-3 py-2 font-medium">Confidence</th>
                    <th className="px-3 py-2 font-medium">Sources</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200">
                  {dossier.claims.map((c) => (
                    <tr key={c.claim_id}>
                      <td className="px-3 py-2.5 text-slate-800 max-w-md">{c.statement}</td>
                      <td className="px-3 py-2.5">
                        <Badge value={c.verification_status} />
                      </td>
                      <td className="px-3 py-2.5 tabular-nums font-medium">
                        {Math.round(c.confidence * 100)}%
                      </td>
                      <td className="px-3 py-2.5">
                        {c.source_ids.length ? (
                          c.source_ids.map((sid) => (
                            <button
                              key={sid}
                              type="button"
                              onClick={() => handleSelectSource(sid)}
                              className="mr-1 px-1.5 py-0.5 rounded bg-brand-light text-brand border border-blue-200 text-[11px]"
                            >
                              {sid}
                            </button>
                          ))
                        ) : (
                          <span className="text-slate-400">None</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Section>
        )}

        {/* References */}
        <Section title="14. Source References">
          <div className="space-y-2">
            {(dossier.references || []).map((ref) => {
              const id = `ref-${ref.source_id.replace(/\s+/g, '-')}`
              const active = highlightedSource === ref.source_id
              return (
                <div
                  key={ref.source_id}
                  id={id}
                  className={`p-3 rounded-md border text-xs transition-colors ${
                    active ? 'bg-brand-light border-blue-400' : 'bg-slate-50 border-slate-200'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-center gap-2 font-medium text-navy-900">
                      <span className="px-1.5 py-0.5 rounded bg-navy-800 text-white text-[10px]">
                        {ref.source_id}
                      </span>
                      {ref.source_type === 'web' && <ExternalLink className="w-3.5 h-3.5 text-brand" />}
                      {ref.source_type === 'document' && <FileText className="w-3.5 h-3.5 text-emerald-700" />}
                      {ref.source_type === 'sql' && <Database className="w-3.5 h-3.5 text-indigo-700" />}
                      {ref.source_type === 'episodic_memory' && <History className="w-3.5 h-3.5 text-amber-700" />}
                      <span>{ref.title}</span>
                      {ref.is_stale && (
                        <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 text-[10px]">
                          <AlertCircle className="w-3 h-3" /> Stale
                        </span>
                      )}
                    </div>
                    <span className="text-[10px] uppercase tracking-wider text-slate-500 shrink-0">
                      {ref.source_type}
                    </span>
                  </div>
                  {ref.url && (
                    <a
                      href={ref.url}
                      target="_blank"
                      rel="noreferrer"
                      className="mt-1 block text-brand hover:underline break-all"
                    >
                      {ref.url}
                    </a>
                  )}
                  {ref.document_name && (
                    <div className="mt-1 text-slate-600">
                      Document: <span className="font-medium">{ref.document_name}</span> &middot; Chunk:{' '}
                      <code className="font-mono text-[11px]">{ref.chunk_id}</code>
                      {ref.page_number ? ` · Page ${ref.page_number}` : ''}
                    </div>
                  )}
                  {ref.sql_query && (
                    <code className="mt-1 block font-mono text-[11px] text-slate-600 bg-white border border-slate-200 rounded p-1.5 break-all">
                      {ref.sql_query}
                    </code>
                  )}
                  {ref.snippet && (
                    <p className="mt-1.5 text-slate-600 line-clamp-3">{ref.snippet}</p>
                  )}
                </div>
              )
            })}
          </div>
        </Section>

        {/* Execution Metadata */}
        <Section title="15. Execution Metadata">
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3 text-xs">
            {Object.entries(dossier.execution_metadata || {}).map(([k, v]) => (
              <div key={k} className="bg-slate-50 border border-slate-200 rounded px-3 py-2">
                <div className="text-[10px] uppercase tracking-wider text-slate-500">
                  {k.replace(/_/g, ' ')}
                </div>
                <div className="mt-0.5 font-medium text-navy-900 break-words">
                  {Array.isArray(v) ? v.join(', ') : String(v)}
                </div>
              </div>
            ))}
          </div>
        </Section>
      </div>
    </div>
  )
}

function Section({ title, children }) {
  return (
    <section>
      <h3 className="text-xs font-semibold uppercase tracking-wider text-navy-800 border-b border-slate-200 pb-1.5 mb-3">
        {title}
      </h3>
      {children}
    </section>
  )
}

function BulletList({ items = [], referencesMap, onSelectSource, empty = 'None recorded.' }) {
  if (!items.length) return <p className="text-slate-400 italic">{empty}</p>
  return (
    <ul className="space-y-1.5 list-disc pl-5">
      {items.map((item, i) => (
        <li key={i}>{renderWithCitations(item, referencesMap, onSelectSource)}</li>
      ))}
    </ul>
  )
}
