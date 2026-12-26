import React, { useCallback, useEffect, useState } from 'react'
import { Sidebar } from './components/Sidebar'
import { Header } from './components/Header'
import { Overview } from './pages/Overview'
import { ResearchWorkspace } from './pages/ResearchWorkspace'
import { KnowledgeBase } from './pages/KnowledgeBase'
import { ResearchHistory } from './pages/ResearchHistory'
import { EvaluationCenter } from './pages/EvaluationCenter'
import { SettingsPage } from './pages/Settings'
import { api } from './lib/api'

export default function App() {
  const [activePage, setActivePage] = useState('overview')
  const [health, setHealth] = useState(null)
  const [mobileOpen, setMobileOpen] = useState(false)
  const [selectedResearchId, setSelectedResearchId] = useState(null)

  const refreshHealth = useCallback(() => {
    api
      .getHealth()
      .then((res) => setHealth(res))
      .catch(() => setHealth(null))
  }, [])

  useEffect(() => {
    refreshHealth()
  }, [refreshHealth])

  const openResearch = (researchId) => {
    setSelectedResearchId(researchId)
    setActivePage('workspace')
  }

  return (
    <div className="min-h-screen flex bg-[#F4F6F9] text-slate-900">
      <Sidebar
        activePage={activePage}
        onNavigate={setActivePage}
        health={health}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
      />

      <div className="flex-1 flex flex-col min-w-0">
        <Header
          activePage={activePage}
          health={health}
          onOpenMobile={() => setMobileOpen(true)}
        />

        <main className="flex-1 p-4 lg:p-8 max-w-[1440px] w-full mx-auto">
          {activePage === 'overview' && (
            <Overview onNavigate={setActivePage} onOpenResearch={openResearch} />
          )}
          {activePage === 'workspace' && (
            <ResearchWorkspace
              selectedResearchId={selectedResearchId}
              onClearSelected={() => setSelectedResearchId(null)}
              health={health}
            />
          )}
          {activePage === 'knowledge' && <KnowledgeBase />}
          {activePage === 'history' && <ResearchHistory onOpenResearch={openResearch} />}
          {activePage === 'evaluation' && <EvaluationCenter />}
          {activePage === 'settings' && <SettingsPage onUpdated={refreshHealth} />}
        </main>
      </div>
    </div>
  )
}
