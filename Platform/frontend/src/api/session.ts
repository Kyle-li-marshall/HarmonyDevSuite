const SESSION_ENDPOINT = '/api/session'
export const SESSION_HEADER = 'X-Suite-Session'

let currentToken: string | null = null
let pendingToken: Promise<string> | null = null

async function requestSessionToken(): Promise<string> {
  const response = await fetch(SESSION_ENDPOINT, {
    method: 'GET',
    headers: { Accept: 'application/json' },
  })
  if (!response.ok) {
    throw new Error(`Failed to bootstrap local session: HTTP ${response.status}`)
  }

  const payload = await response.json() as { token?: unknown }
  const token = typeof payload.token === 'string' ? payload.token : ''
  if (!/^[0-9a-f]{64}$/.test(token)) {
    throw new Error('Backend returned an invalid local session token')
  }
  return token
}

export function getSessionToken(): Promise<string> {
  if (currentToken) return Promise.resolve(currentToken)
  if (pendingToken) return pendingToken

  pendingToken = requestSessionToken()
    .then((token) => {
      currentToken = token
      return token
    })
    .finally(() => {
      pendingToken = null
    })
  return pendingToken
}

export function refreshSessionToken(rejectedToken?: string): Promise<string> {
  if (!rejectedToken || currentToken === rejectedToken) {
    currentToken = null
  }
  return getSessionToken()
}

export function requiresSessionToken(method?: string): boolean {
  return ['post', 'put', 'patch', 'delete'].includes((method || '').toLowerCase())
}
