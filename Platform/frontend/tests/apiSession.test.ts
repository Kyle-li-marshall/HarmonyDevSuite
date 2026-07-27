import { afterEach, describe, expect, it, vi } from 'vitest'


const FIRST_TOKEN = 'a'.repeat(64)
const REFRESHED_TOKEN = 'b'.repeat(64)

function sessionResponse(token: string) {
  return {
    ok: true,
    status: 200,
    json: async () => ({ token }),
  }
}

async function freshApi(tokens: string[]) {
  vi.resetModules()
  const fetchMock = vi.fn()
  for (const token of tokens) {
    fetchMock.mockResolvedValueOnce(sessionResponse(token))
  }
  vi.stubGlobal('fetch', fetchMock)

  const apiModule = await import('../src/api')
  const axiosModule = await import('axios')
  return {
    api: apiModule.default,
    fetchMock,
    AxiosError: axiosModule.AxiosError,
  }
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('local session API client', () => {
  it('bootstraps once and attaches the session header to concurrent writes', async () => {
    const { api, fetchMock } = await freshApi([FIRST_TOKEN])
    const seenHeaders: string[] = []
    api.defaults.adapter = async (config) => {
      seenHeaders.push(String(config.headers.get('X-Suite-Session')))
      return {
        data: {},
        status: 200,
        statusText: 'OK',
        headers: {},
        config,
      }
    }

    await Promise.all([
      api.post('/tasks', {}),
      api.put('/config', {}),
    ])

    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(fetchMock).toHaveBeenCalledWith('/api/session', {
      method: 'GET',
      headers: { Accept: 'application/json' },
    })
    expect(seenHeaders).toEqual([FIRST_TOKEN, FIRST_TOKEN])
  })

  it('does not bootstrap a session for read-only requests', async () => {
    const { api, fetchMock } = await freshApi([])
    api.defaults.adapter = async (config) => ({
      data: {},
      status: 200,
      statusText: 'OK',
      headers: {},
      config,
    })

    await api.get('/scenarios')

    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('refreshes an invalid session and retries a write only once', async () => {
    const { api, fetchMock, AxiosError } = await freshApi([
      FIRST_TOKEN,
      REFRESHED_TOKEN,
    ])
    const seenHeaders: string[] = []
    api.defaults.adapter = async (config) => {
      const token = String(config.headers.get('X-Suite-Session'))
      seenHeaders.push(token)
      if (seenHeaders.length === 1) {
        const response = {
          data: { detail: 'Missing or invalid session token' },
          status: 401,
          statusText: 'Unauthorized',
          headers: {},
          config,
        }
        throw new AxiosError(
          'Request failed with status code 401',
          'ERR_BAD_REQUEST',
          config,
          undefined,
          response,
        )
      }
      return {
        data: { id: 'task-1' },
        status: 200,
        statusText: 'OK',
        headers: {},
        config,
      }
    }

    const response = await api.post('/tasks', {})

    expect(response.data).toEqual({ id: 'task-1' })
    expect(fetchMock).toHaveBeenCalledTimes(2)
    expect(seenHeaders).toEqual([FIRST_TOKEN, REFRESHED_TOKEN])
  })
})
