import { useSystemStatus } from '../hooks/useSystemStatus'

function Dot({ ok }: { ok: boolean | null }) {
  const color = ok === null ? 'bg-slate-300' : ok ? 'bg-emerald-500' : 'bg-rose-500'
  return <span className={`inline-block h-2.5 w-2.5 rounded-full ${color}`} aria-hidden />
}

function Row({ label, ok, detail }: { label: string; ok: boolean | null; detail: string }) {
  return (
    <li className="flex items-center justify-between py-2.5">
      <span className="flex items-center gap-2.5 font-medium">
        <Dot ok={ok} />
        {label}
      </span>
      <span className="text-sm text-slate-500" data-testid={`status-${label.toLowerCase()}`}>
        {detail}
      </span>
    </li>
  )
}

export function SystemStatusCard() {
  const { loading, health, readiness, error, refresh } = useSystemStatus()

  const apiOk = loading ? null : !!health
  const dbOk = loading ? null : readiness?.database.ok ?? false
  const db = readiness?.database

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
      <div className="mb-3 flex items-center justify-between">
        <h2 className="text-lg font-semibold">System status</h2>
        <button
          onClick={refresh}
          className="rounded-lg border border-slate-200 px-3 py-1 text-sm hover:bg-slate-50"
        >
          Refresh
        </button>
      </div>
      <ul className="divide-y divide-slate-100">
        <Row label="Frontend" ok={true} detail="Running" />
        <Row
          label="API"
          ok={apiOk}
          detail={loading ? 'Checking…' : health ? `v${health.version} · ${health.environment}` : 'Unreachable'}
        />
        <Row
          label="Database"
          ok={dbOk}
          detail={
            loading
              ? 'Checking…'
              : db?.ok
                ? `${db.dialect} · ${db.latency_ms} ms`
                : db
                  ? `Unavailable (${db.error ?? 'error'})`
                  : 'Unknown'
          }
        />
      </ul>
      {error && <p className="mt-3 text-sm text-rose-600">{error}</p>}
    </section>
  )
}
