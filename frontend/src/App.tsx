import { SystemStatusCard } from './components/SystemStatusCard'

export default function App() {
  return (
    <div className="min-h-screen">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
          <div className="flex items-center gap-2">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-600 font-bold text-white">
              K
            </div>
            <span className="text-lg font-semibold">
              KneePulse <span className="text-brand-600">AI</span>
            </span>
          </div>
          <span className="rounded-full bg-amber-100 px-3 py-1 text-xs font-medium text-amber-800">
            Development build · not for clinical use
          </span>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-6 py-10">
        <h1 className="text-2xl font-bold">Knee rehabilitation monitoring</h1>
        <p className="mt-1 text-slate-500">
          Patient and physiotherapist dashboards will appear here in later phases.
        </p>
        <div className="mt-8 max-w-lg">
          <SystemStatusCard />
        </div>
      </main>
    </div>
  )
}
