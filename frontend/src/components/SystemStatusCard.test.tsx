import { render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { SystemStatusCard } from './SystemStatusCard'

function mockFetch(responses: Record<string, { status: number; body: unknown }>) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      const key = Object.keys(responses).find((k) => url.endsWith(k))!
      const r = responses[key]
      return new Response(JSON.stringify(r.body), { status: r.status })
    }),
  )
}

afterEach(() => vi.unstubAllGlobals())

describe('SystemStatusCard', () => {
  it('shows API and database as healthy', async () => {
    mockFetch({
      '/health': {
        status: 200,
        body: { status: 'ok', service: 'K', version: '0.1.0', environment: 'test', timestamp: '' },
      },
      '/health/ready': {
        status: 200,
        body: { status: 'ready', database: { ok: true, dialect: 'postgresql', latency_ms: 1.2, error: null } },
      },
    })
    render(<SystemStatusCard />)
    await waitFor(() => expect(screen.getByTestId('status-api')).toHaveTextContent('v0.1.0'))
    expect(screen.getByTestId('status-database')).toHaveTextContent('postgresql')
  })

  it('reports database unavailable on 503', async () => {
    mockFetch({
      '/health': {
        status: 200,
        body: { status: 'ok', service: 'K', version: '0.1.0', environment: 'test', timestamp: '' },
      },
      '/health/ready': {
        status: 503,
        body: { status: 'unavailable', database: { ok: false, dialect: 'postgresql', latency_ms: null, error: 'OperationalError' } },
      },
    })
    render(<SystemStatusCard />)
    await waitFor(() => expect(screen.getByTestId('status-database')).toHaveTextContent('Unavailable'))
  })

  it('reports API unreachable on network failure', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('Failed to fetch') }))
    render(<SystemStatusCard />)
    await waitFor(() => expect(screen.getByTestId('status-api')).toHaveTextContent('Unreachable'))
  })
})
