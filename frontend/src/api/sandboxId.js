// One sandbox per browser tab, kept in sessionStorage so logging out and back in as a different
// user (even after a refresh or the 401 redirect) lands in the same sandbox and sees the reports
// you just filed. A new tab/window starts a fresh sandbox; the dashboard's "Reset My Sandbox"
// button or the server's 2-hour idle purge cleans it up.
const STORAGE_KEY = 'sandboxId'

// crypto.randomUUID is undefined on non-secure origins (plain http over a LAN IP/tunnel), which
// would crash the whole app at import time, so fall back to getRandomValues, then Math.random.
function makeId() {
  if (typeof crypto !== 'undefined') {
    if (crypto.randomUUID) return crypto.randomUUID()
    if (crypto.getRandomValues) {
      return Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, '0')).join('')
    }
  }
  return Array.from({ length: 32 }, () => Math.floor(Math.random() * 16).toString(16)).join('')
}

function loadOrCreateId() {
  try {
    const existing = sessionStorage.getItem(STORAGE_KEY)
    if (existing) return existing
    const fresh = makeId()
    sessionStorage.setItem(STORAGE_KEY, fresh)
    return fresh
  } catch {
    return makeId() // storage blocked: still works, just per page load
  }
}

const sandboxId = loadOrCreateId()

export function getSandboxId() {
  return sandboxId
}
