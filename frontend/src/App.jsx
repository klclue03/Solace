import { useState } from "react";
import { submitResponse } from "./api";
import QuestionsScreen from "./screens/QuestionsScreen";
import "./App.css";

const USER_ID_PATTERN = /^[A-Za-z0-9_.-]{1,100}$/;

function ResultPreview({ result, onRestart }) {
  return (
    <section className="result-preview">
      <h1>Your results</h1>
      <p className="overall">
        <strong>{result.overall.toFixed(1)}</strong> / 100
      </p>
      <p>Higher than {Math.round(result.overall)}% of people in the training data.</p>
      <ul>
        {Object.entries(result.subscores).map(([dimension, value]) => (
          <li key={dimension}>
            {dimension}: {value.toFixed(1)}
          </li>
        ))}
        <li>rest: {result.rest.toFixed(1)}</li>
      </ul>
      {result.support && <p className={`support ${result.support.level}`}>{result.support.message}</p>}
      <button type="button" onClick={onRestart}>
        Answer again
      </button>
    </section>
  );
}

export default function App() {
  const [userId, setUserId] = useState("");
  const [result, setResult] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);

  async function handleSubmit(answers) {
    if (!USER_ID_PATTERN.test(userId)) {
      setError("Enter a user ID first (letters, numbers, dots, dashes or underscores).");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      setResult(await submitResponse({ userId, answers }));
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="app">
      {result ? (
        <ResultPreview result={result} onRestart={() => setResult(null)} />
      ) : (
        <>
          <label className="user-id">
            User ID
            <input
              value={userId}
              onChange={(event) => setUserId(event.target.value.trim())}
              placeholder="e.g. alice"
              autoComplete="off"
            />
          </label>
          <QuestionsScreen onSubmit={handleSubmit} submitting={submitting} error={error} />
        </>
      )}
    </main>
  );
}
