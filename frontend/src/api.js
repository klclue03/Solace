async function request(path, options = {}) {
  const res = await fetch(`/api${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const body = await res.json().catch(() => null);
  if (!res.ok) {
    const detail = body?.detail;
    const message = Array.isArray(detail) ? detail.map(d => d.msg).join(", ") : detail;
    throw new Error(message || `Request failed (${res.status})`);
  }
  return body;
}

export const getQuestions = () => request("/questions");

export const getHistory = (userId) => request(`/users/${encodeURIComponent(userId)}/responses`);

export const extractJournal = (entries) =>
  request("/journal/extract", { method: "POST", body: JSON.stringify({ entries }) });

export const submitResponse = ({ userId, answers, source = "survey", journal = null }) =>
  request("/responses", {
    method: "POST",
    body: JSON.stringify({ user_id: userId, answers, source, journal }),
  });