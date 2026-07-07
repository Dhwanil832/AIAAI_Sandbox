// Generated once when this module is first loaded (i.e. once per full page
// load/refresh) — intentionally NOT persisted to localStorage/sessionStorage.
// A hard refresh means a brand new sandbox; client-side route navigation within
// the same tab keeps reusing this same id since the module stays loaded.
const sandboxId = crypto.randomUUID()

export function getSandboxId() {
  return sandboxId
}
