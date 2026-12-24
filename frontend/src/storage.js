export function readStorage(key) {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

export function writeStorage(key, value) {
  try {
    if (value == null) localStorage.removeItem(key);
    else localStorage.setItem(key, value);
  } catch {
    return;
  }
}

// Drafts of a check-in in progress, kept in session storage: they survive a page refresh
// but go when the tab is closed, so journal text isn't left on the device. Each user's
// drafts are kept apart, and removed once the check-in is saved or they sign out.
const DRAFT_PREFIX = "wellbeing.draft.";

export function readDraft(key) {
  try {
    const value = sessionStorage.getItem(DRAFT_PREFIX + key);
    return value == null ? null : JSON.parse(value);
  } catch {
    return null;
  }
}

export function writeDraft(key, value) {
  try {
    if (value == null) sessionStorage.removeItem(DRAFT_PREFIX + key);
    else sessionStorage.setItem(DRAFT_PREFIX + key, JSON.stringify(value));
  } catch {
    return;
  }
}

export function clearDrafts(username) {
  try {
    const prefix = `${DRAFT_PREFIX}${username}.`;
    Object.keys(sessionStorage)
      .filter((key) => key.startsWith(prefix))
      .forEach((key) => sessionStorage.removeItem(key));
  } catch {
    return;
  }
}
