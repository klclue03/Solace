import { useState } from "react";
import { deleteAccount, downloadExport } from "../api";
import ConsentCard from "../components/ConsentCard";

function ExportCard({ count }) {
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState(null);

  async function download(format) {
    setBusy(format);
    setError(null);
    try {
      await downloadExport(format);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="card">
      <h2>Download your data</h2>
      <p>
        Get a copy of your account and{" "}
        {count === 1 ? "your 1 check-in" : `all ${count} check-ins`}. JSON
        includes everything, including the short journal quotes we saved and any
        pet photos you uploaded. CSV has one row per check-in with your scores
        and answers, ready for a spreadsheet.
      </p>
      <div className="actions">
        <button
          type="button"
          className="secondary"
          disabled={busy !== null}
          onClick={() => download("json")}
        >
          {busy === "json" ? "Preparing…" : "Download JSON"}
        </button>
        <button
          type="button"
          className="secondary"
          disabled={busy !== null}
          onClick={() => download("csv")}
        >
          {busy === "csv" ? "Preparing…" : "Download CSV"}
        </button>
      </div>
      {error && <p className="status error">{error}</p>}
    </div>
  );
}

function DeleteAccountCard({ username, onDeleted }) {
  const [password, setPassword] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  async function handleSubmit(event) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await deleteAccount(password);
      onDeleted();
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }

  return (
    <form className="card danger-zone" onSubmit={handleSubmit}>
      <h2>Delete your account</h2>
      <p>
        This permanently deletes the account <strong>{username}</strong> and
        every check-in saved with it. It can't be undone, so download your data
        first if you want to keep it.
      </p>
      <label className="field">
        Enter your password to confirm
        <input
          type="password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          autoComplete="current-password"
        />
      </label>
      <label className="checkbox">
        <input
          type="checkbox"
          checked={confirmed}
          onChange={(event) => setConfirmed(event.target.checked)}
        />
        I understand my account and all my check-ins will be permanently
        deleted.
      </label>
      {error && <p className="status error">{error}</p>}
      <button
        type="submit"
        className="primary danger"
        disabled={!password || !confirmed || busy}
      >
        {busy ? "Deleting…" : "Delete my account"}
      </button>
    </form>
  );
}

export default function DataScreen({ username, count, onBack, onDeleted }) {
  return (
    <section className="screen data-screen">
      <header>
        <button type="button" className="link back" onClick={onBack}>
          ← Back
        </button>
        <h1>Your data</h1>
        <p>You're in control of everything saved to your account.</p>
      </header>
      <ExportCard count={count} />
      <ConsentCard />
      <DeleteAccountCard username={username} onDeleted={onDeleted} />
    </section>
  );
}
