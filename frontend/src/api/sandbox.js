import client from './client'
import { getSandboxId } from './sandboxId'

// Fired on tab close or refresh — best effort, may not always land.
// The manual "Reset My Sandbox" button is the reliable path; this is a bonus.
export function sendCleanupBeacon() {
  const payload = JSON.stringify({ sandbox_id: getSandboxId() })
  const blob = new Blob([payload], { type: 'application/json' })
  navigator.sendBeacon('/api/sandbox/cleanup-beacon', blob)
}

export async function resetSandbox() {
  const res = await client.post('/sandbox/reset')
  return res.data
}
