import { readStorage, writeStorage } from "./storage";

const TOKEN_KEY = "wellbeing.token";

let token = readStorage(TOKEN_KEY);
let onUnauthorized = () => {};

function storeToken(value) {
  token = value;
  writeStorage(TOKEN_KEY, value || null);
}

export const hasToken = () => Boolean(token);

export function setUnauthorizedHandler(handler) {
  onUnauthorized = handler;
}

// The phone app has no Vite proxy, so it's built with the server's full address.
const API_BASE = (import.meta.env.VITE_API_URL || "/api").replace(/\/$/, "");

async function request(
  path,
  { raw = false, contentType = "application/json", ...options } = {},
) {
  const headers = { "Content-Type": contentType };
  if (token) headers.Authorization = `Bearer ${token}`;
  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (raw && res.ok) return res;
  const body = await res.json().catch(() => null);
  if (!res.ok) {
    const detail = body?.detail;
    const message = Array.isArray(detail)
      ? detail.map((d) => d.msg).join(", ")
      : detail;
    if (res.status === 401 && !path.startsWith("/auth/")) {
      storeToken(null);
      onUnauthorized(message);
    }
    throw new Error(message || `Request failed (${res.status})`);
  }
  return body;
}

async function startSession(path, username, password) {
  const session = await request(path, {
    method: "POST",
    body: JSON.stringify({ username, password }),
  });
  storeToken(session.token);
  return session;
}

export const register = (username, password) =>
  startSession("/auth/register", username, password);

export const login = (username, password) =>
  startSession("/auth/login", username, password);

export async function logout() {
  try {
    if (token) await request("/auth/logout", { method: "POST" });
  } finally {
    storeToken(null);
  }
}

export async function getMe() {
  try {
    return await request("/auth/me");
  } catch (err) {
    storeToken(null);
    throw err;
  }
}

export const getQuestions = () => request("/questions");

export const getHistory = () => request("/me/responses");

export const extractJournal = (entries, aiRead = false) =>
  request("/journal/extract", {
    method: "POST",
    body: JSON.stringify({ entries, ai_read: aiRead }),
  });

export const submitResponse = ({
  answers,
  source = "survey",
  journal = null,
}) =>
  request("/responses", {
    method: "POST",
    body: JSON.stringify({ answers, source, journal }),
  });

export const deleteResponse = (id) =>
  request(`/me/responses/${id}`, { method: "DELETE" });

export async function deleteAccount(password) {
  await request("/me", {
    method: "DELETE",
    body: JSON.stringify({ password }),
  });
  storeToken(null);
}

export async function downloadExport(format) {
  const res = await request(`/me/export?format=${format}`, { raw: true });
  const match = /filename="([^"]+)"/.exec(
    res.headers.get("Content-Disposition") || "",
  );
  const url = URL.createObjectURL(await res.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = match ? match[1] : `wellbeing-export.${format}`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export const getSuggestions = (responseId) =>
  request(`/me/responses/${responseId}/suggestions`);

export const personalizeSuggestions = (responseId, journalEntries = null) =>
  request(`/me/responses/${responseId}/suggestions/personalize`, {
    method: "POST",
    body: JSON.stringify({ journal_entries: journalEntries }),
  });

export const getConsents = () => request("/me/consents");

export const setConsent = (scope, granted) =>
  request(`/me/consents/${scope}`, {
    method: "PUT",
    body: JSON.stringify({ granted }),
  });

// Asked for once per sign-in and day; kept in memory only (API Ninjas' free plan).
let quote = { key: null, promise: null };

export function getDailyQuote() {
  const key = `${token}|${new Date().toDateString()}`;
  if (quote.key !== key) {
    const promise = request("/me/quote").catch(() => {
      if (quote.promise === promise) quote = { key: null, promise: null };
      return { quote: null };
    });
    quote = { key, promise };
  }
  return quote.promise;
}

export const getStations = () => request("/radio/stations");

// Track URLs from the API are paths under it; audio elements fetch them directly.
export const trackUrl = (path) => `${API_BASE}${path}`;

export const getPetGallery = () => request("/pets/gallery");

export const getMyPets = () => request("/me/pets");

// Your own photos need the sign-in token, which an <img> can't send: fetch them and show
// them from a local object URL (revoke it when done).
export async function petPhotoUrl(id) {
  const res = await request(`/me/pets/${id}`, { raw: true });
  return URL.createObjectURL(await res.blob());
}

export const uploadPetPhoto = (jpeg) =>
  request("/me/pets", {
    method: "POST",
    body: jpeg,
    contentType: "image/jpeg",
  });

export const deletePetPhoto = (id) =>
  request(`/me/pets/${id}`, { method: "DELETE" });
