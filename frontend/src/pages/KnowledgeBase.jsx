import React, { useEffect, useState } from 'react'
import { Upload, Trash2, Search, FileText, Loader2 } from 'lucide-react'
import { api } from '../lib/api'
import { Badge } from '../components/Badge'

function formatBytes(bytes) {
  if (!bytes) return '0 B'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

export function KnowledgeBase() {
  const [docs, setDocs] = useState([])
  const [loading, setLoading] = useState(true)
  const [uploading, setUploading] = useState(false)
  const [dragActive, setDragActive] = useState(false)
  const [message, setMessage] = useState({ type: '', text: '' })

  const [query, setQuery] = useState('')
  const [searching, setSearching] = useState(false)
  const [searchResults, setSearchResults] = useState(null)

  const loadDocs = () => {
    setLoading(true)
    api
      .listDocuments()
      .then((res) => setDocs(res.items || []))
      .catch((err) => setMessage({ type: 'error', text: err.message }))
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    loadDocs()
  }, [])

  const handleUpload = async (file) => {
    if (!file) return
    setUploading(true)
    setMessage({ type: '', text: '' })
    try {
      const doc = await api.uploadDocument(file)
      setMessage({
        type: 'success',
        text: `Indexed "${doc.filename}" (${doc.chunk_count} chunks, ${doc.page_count} page(s)).`,
      })
      loadDocs()
    } catch (err) {
      setMessage({ type: 'error', text: err.message })
    } finally {
      setUploading(false)
    }
  }

  const handleDelete = async (docId, filename) => {
    try {
      await api.deleteDocument(docId)
      setMessage({ type: 'success', text: `Deleted "${filename}" from index.` })
      loadDocs()
    } catch (err) {
      setMessage({ type: 'error', text: err.message })
    }
  }

  const handleSearch = async (e) => {
    e.preventDefault()
    if (!query.trim()) return
    setSearching(true)
    setMessage({ type: '', text: '' })
    try {
      const res = await api.searchKnowledge({ query: query.trim(), top_k: 6, min_relevance: 0.1 })
      setSearchResults(res)
    } catch (err) {
      setMessage({ type: 'error', text: err.message })
    } finally {
      setSearching(false)
    }
  }

  return (
    <div className="space-y-6">
      {/* Upload Dropzone */}
      <div
        onDragOver={(e) => {
          e.preventDefault()
          setDragActive(true)
        }}
        onDragLeave={() => setDragActive(false)}
        onDrop={(e) => {
          e.preventDefault()
          setDragActive(false)
          const file = e.dataTransfer.files?.[0]
          if (file) handleUpload(file)
        }}
        className={`bg-white rounded-lg border-2 border-dashed p-8 text-center transition-colors ${
          dragActive ? 'border-brand bg-brand-light/40' : 'border-slate-300'
        }`}
      >
        <div className="w-11 h-11 rounded-full bg-navy-50 text-navy-800 flex items-center justify-center mx-auto mb-3">
          {uploading ? (
            <Loader2 className="w-5 h-5 animate-spin text-brand" />
          ) : (
            <Upload className="w-5 h-5" />
          )}
        </div>
        <h2 className="text-sm font-semibold text-navy-900">
          {uploading ? 'Extracting, chunking & embedding document...' : 'Upload Enterprise Documents'}
        </h2>
        <p className="mt-1 text-xs text-slate-500">
          Supports PDF, Markdown (`.md`), and HTML (`.html`, `.htm`). Stored persistently in ChromaDB.
        </p>
        <label className="mt-4 inline-flex items-center gap-2 px-4 py-2 rounded-md bg-navy-900 hover:bg-navy-800 text-white text-xs font-medium cursor-pointer transition-colors">
          Select File
          <input
            type="file"
            accept=".pdf,.md,.markdown,.html,.htm"
            className="hidden"
            disabled={uploading}
            onChange={(e) => {
              const f = e.target.files?.[0]
              if (f) handleUpload(f)
              e.target.value = ''
            }}
          />
        </label>
      </div>

      {message.text && (
        <div
          className={`rounded-md border px-4 py-2.5 text-xs ${
            message.type === 'error'
              ? 'bg-rose-50 border-rose-200 text-rose-800'
              : 'bg-emerald-50 border-emerald-200 text-emerald-800'
          }`}
        >
          {message.text}
        </div>
      )}

      {/* Semantic Search Panel */}
      <div className="bg-white rounded-lg border border-slate-200 shadow-card p-5 space-y-4">
        <h2 className="text-sm font-semibold text-navy-900">Semantic Knowledge Search</h2>
        <form onSubmit={handleSearch} className="flex flex-col sm:flex-row gap-2.5">
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Query indexed enterprise documents by meaning (e.g., DORA ICT third-party risk requirements)..."
            className="flex-1 rounded-md border border-slate-300 px-3.5 py-2 text-sm focus:border-brand focus:ring-1 focus:ring-brand"
          />
          <button
            type="submit"
            disabled={searching}
            className="inline-flex items-center justify-center gap-2 px-4 py-2 rounded-md bg-brand hover:bg-brand-hover disabled:bg-slate-400 text-white text-xs font-semibold transition-colors"
          >
            {searching ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Search className="w-3.5 h-3.5" />}
            Search
          </button>
        </form>

        {searchResults && (
          <div className="space-y-2.5 pt-2">
            <div className="text-xs text-slate-500">
              {searchResults.total_hits} matching chunk(s) using{' '}
              <code className="font-mono text-[11px]">{searchResults.embedding_model}</code>
            </div>
            {searchResults.results.length === 0 ? (
              <p className="text-xs text-slate-500 italic">
                No chunks met the relevance threshold. Try uploading documents or broadening your query.
              </p>
            ) : (
              searchResults.results.map((hit) => (
                <div
                  key={hit.chunk_id}
                  className="p-3.5 rounded-md border border-slate-200 bg-slate-50 text-xs space-y-1.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2 font-medium text-navy-900">
                      <FileText className="w-3.5 h-3.5 text-brand" />
                      <span>{hit.document_name}</span>
                      <code className="font-mono text-[10px] text-slate-500">{hit.chunk_id}</code>
                      {hit.page_number ? (
                        <span className="text-[10px] text-slate-500">p.{hit.page_number}</span>
                      ) : null}
                    </div>
                    <span className="px-2 py-0.5 rounded bg-brand-light text-brand border border-blue-200 font-semibold tabular-nums text-[11px]">
                      {(hit.relevance_score * 100).toFixed(1)}% match
                    </span>
                  </div>
                  <p className="text-slate-700 leading-relaxed whitespace-pre-line">{hit.text}</p>
                </div>
              ))
            )}
          </div>
        )}
      </div>

      {/* Indexed Document Table */}
      <div className="bg-white rounded-lg border border-slate-200 shadow-card overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-200 flex items-center justify-between">
          <h2 className="text-sm font-semibold text-navy-900">
            Indexed Documents ({docs.length})
          </h2>
        </div>
        {loading ? (
          <div className="p-6 text-xs text-slate-500">Loading documents...</div>
        ) : docs.length === 0 ? (
          <div className="p-6 text-xs text-slate-500">
            No documents indexed yet. Sample documents are ready in the repository&apos;s{' '}
            <code className="font-mono">sample_docs/</code> folder.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                <tr>
                  <th className="px-5 py-2.5 font-medium">Document</th>
                  <th className="px-4 py-2.5 font-medium">Type</th>
                  <th className="px-4 py-2.5 font-medium">Size</th>
                  <th className="px-4 py-2.5 font-medium">Chunks</th>
                  <th className="px-4 py-2.5 font-medium">Status</th>
                  <th className="px-4 py-2.5 font-medium">Embedding</th>
                  <th className="px-5 py-2.5 font-medium text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {docs.map((doc) => (
                  <tr key={doc.document_id} className="hover:bg-slate-50/70">
                    <td className="px-5 py-3 font-medium text-navy-900">{doc.filename}</td>
                    <td className="px-4 py-3 uppercase text-slate-600">{doc.file_type}</td>
                    <td className="px-4 py-3 tabular-nums text-slate-600">
                      {formatBytes(doc.file_size_bytes)}
                    </td>
                    <td className="px-4 py-3 tabular-nums font-medium text-slate-800">
                      {doc.chunk_count}
                    </td>
                    <td className="px-4 py-3">
                      <Badge value={doc.status} />
                    </td>
                    <td className="px-4 py-3">
                      <span className="font-mono text-[10px] text-slate-600">
                        {doc.embedding_model || '—'}
                      </span>
                    </td>
                    <td className="px-5 py-3 text-right">
                      <button
                        type="button"
                        onClick={() => handleDelete(doc.document_id, doc.filename)}
                        className="inline-flex items-center gap-1 text-rose-600 hover:text-rose-800 font-medium"
                      >
                        <Trash2 className="w-3.5 h-3.5" /> Delete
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
