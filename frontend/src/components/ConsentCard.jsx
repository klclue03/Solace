import { useEffect, useState } from "react";
import { getConsents, setConsent } from "../api";
import { formatDate } from "../format";
import "./ConsentCard.css";

function Explanation({ provider }) {
  return (
    <p>
      Solace can use an AI model to tailor its suggestions to you. It runs on
      Solace's own server{provider && ` (${provider.name})`}, so nothing is sent
      to an outside company. If you turn this on, after each check-in it reads
      your answers, well-being scores, last few scores and the short journal
      quotes we save. The AI can only choose ideas from Solace's research-based
      library, and every idea is checked before you see it. If anything goes
      wrong, you'll see our standard suggestions instead.
    </p>
  );
}

function Switch({ id, checked, disabled, onChange, label, description }) {
  return (
    <div className={disabled ? "consent-row disabled" : "consent-row"}>
      <div>
        <label htmlFor={id} className="consent-label">
          {label}
        </label>
        <p className="consent-description">{description}</p>
      </div>
      <input
        id={id}
        type="checkbox"
        role="switch"
        className="switch"
        checked={checked}
        disabled={disabled}
        onChange={(event) => onChange(event.target.checked)}
      />
    </div>
  );
}

export default function ConsentCard() {
  const [consents, setConsents] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    let cancelled = false;
    getConsents()
      .then((data) => !cancelled && setConsents(data))
      .catch((err) => !cancelled && setError(err.message));
    return () => {
      cancelled = true;
    };
  }, []);

  async function update(scope, granted) {
    setBusy(true);
    setError(null);
    try {
      setConsents(await setConsent(scope, granted));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  const suggestionsOn = consents?.ai_suggestions.granted ?? false;
  const available = consents?.ai_available ?? false;
  const updatedAt = consents?.ai_suggestions.updated_at;

  return (
    <div className="card">
      <div className="title-row">
        <h2>AI-personalised suggestions</h2>
        {consents && !available && <span className="tag">Not set up</span>}
      </div>
      <Explanation provider={consents?.ai_provider} />
      <p className="consent-note">
        {available
          ? "You can change this at any time. Turning it off stops the AI reading anything new."
          : "AI suggestions aren't set up on this server yet, so nothing is used. Your choice is saved for when they are."}
      </p>

      {consents && (
        <div className="consent-options">
          <Switch
            id="consent-ai"
            label="Personalise my suggestions with AI"
            description="Uses your scores, history and short journal quotes."
            checked={suggestionsOn}
            disabled={busy}
            onChange={(granted) => update("ai_suggestions", granted)}
          />
          <Switch
            id="consent-text"
            label="Also use my full journal entries"
            description="Only for journals you write while this is on, and you can untick it for any entry. Solace still never saves your full text."
            checked={consents.ai_journal_text.granted}
            disabled={busy || !suggestionsOn}
            onChange={(granted) => update("ai_journal_text", granted)}
          />
        </div>
      )}

      {updatedAt && (
        <p className="consent-note">Last changed {formatDate(updatedAt)}.</p>
      )}
      {error && <p className="status error">{error}</p>}
    </div>
  );
}
