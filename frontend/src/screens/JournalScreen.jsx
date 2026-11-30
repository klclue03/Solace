import { useState } from "react";
import { extractJournal } from "../api";
import ScaleQuestion from "../components/ScaleQuestion";
import SupportMessage from "../components/SupportMessage";

const MAX_CHARS = 10_000;

function WriteStep({
  prompts,
  privacyNotice,
  entries,
  setEntries,
  onAnalyse,
  onBack,
  busy,
  error,
}) {
  const hasText = entries.some((entry) => entry.trim());

  function update(index, text) {
    setEntries((current) =>
      current.map((entry, i) => (i === index ? text : entry)),
    );
  }

  return (
    <form
      className="screen journal-screen"
      onSubmit={(event) => {
        event.preventDefault();
        onAnalyse();
      }}
    >
      <header>
        <button type="button" className="link back" onClick={onBack}>
          ← Back
        </button>
        <h1>Journal</h1>
        <p>
          Write as much or as little as you like. Skip any prompt you don't want
          to answer.
        </p>
        <p className="privacy">{privacyNotice}</p>
      </header>

      {prompts.map((prompt, index) => (
        <label key={prompt} className="journal-prompt">
          <span>{prompt}</span>
          <textarea
            rows={4}
            maxLength={MAX_CHARS}
            value={entries[index]}
            onChange={(event) => update(index, event.target.value)}
          />
        </label>
      ))}

      {error && <p className="status error">{error}</p>}

      <button type="submit" className="primary" disabled={!hasText || busy}>
        {busy ? "Reading your journal…" : "Continue"}
      </button>
    </form>
  );
}

function ReviewStep({
  questions,
  extraction,
  answers,
  setAnswer,
  onSubmit,
  onBack,
  submitting,
  error,
}) {
  const byId = Object.fromEntries(questions.map((q) => [q.id, q]));
  const found = extraction.found.map((id) => byId[id]);
  const unclear = extraction.unclear.map((id) => byId[id]);
  const complete = questions.every((q) => answers[q.id] !== undefined);

  return (
    <form
      className="screen journal-screen"
      onSubmit={(event) => {
        event.preventDefault();
        onSubmit();
      }}
    >
      <header>
        <button type="button" className="link back" onClick={onBack}>
          ← Edit journal
        </button>
        <h1>Check your answers</h1>
      </header>

      <SupportMessage support={extraction.support} />

      {found.length > 0 && (
        <section className="journal-section">
          <h2>From your journal</h2>
          <p>
            We read these from what you wrote. Change any that don't look right.
          </p>
          {found.map((question) => {
            const info = extraction.items[question.id];
            return (
              <ScaleQuestion
                key={question.id}
                question={question}
                value={answers[question.id]}
                onChange={setAnswer}
                extraOption={info.value}
              >
                <blockquote className="evidence">“{info.evidence}”</blockquote>
              </ScaleQuestion>
            );
          })}
        </section>
      )}

      {unclear.length > 0 && (
        <section className="journal-section">
          <h2>A few more questions</h2>
          <p>Your journal didn't cover these clearly.</p>
          {unclear.map((question) => {
            const info = extraction.items[question.id];
            return (
              <ScaleQuestion
                key={question.id}
                question={question}
                value={answers[question.id]}
                onChange={setAnswer}
              >
                {info.value != null && (
                  <p className="hint">
                    Your journal might suggest about {info.value} (“
                    {info.evidence}”).
                  </p>
                )}
              </ScaleQuestion>
            );
          })}
        </section>
      )}

      {error && <p className="status error">{error}</p>}

      <button
        type="submit"
        className="primary"
        disabled={!complete || submitting}
      >
        {submitting ? "Calculating…" : "See my results"}
      </button>
      {!complete && (
        <p className="hint">Answer every question above to see your results.</p>
      )}
    </form>
  );
}

export default function JournalScreen({
  meta,
  onSubmit,
  onBack,
  submitting = false,
  error = null,
}) {
  const [entries, setEntries] = useState(() =>
    meta.journal_prompts.map(() => ""),
  );
  const [extraction, setExtraction] = useState(null);
  const [answers, setAnswers] = useState({});
  const [busy, setBusy] = useState(false);
  const [extractError, setExtractError] = useState(null);

  async function analyse() {
    setBusy(true);
    setExtractError(null);
    try {
      const result = await extractJournal(entries);
      const prefilled = Object.fromEntries(
        result.found.map((id) => [id, result.items[id].value]),
      );
      setExtraction(result);
      setAnswers(prefilled);
      window.scrollTo(0, 0);
    } catch (err) {
      setExtractError(err.message);
    } finally {
      setBusy(false);
    }
  }

  if (!extraction) {
    return (
      <WriteStep
        prompts={meta.journal_prompts}
        privacyNotice={meta.privacy_notice}
        entries={entries}
        setEntries={setEntries}
        onAnalyse={analyse}
        onBack={onBack}
        busy={busy}
        error={extractError}
      />
    );
  }

  return (
    <ReviewStep
      questions={meta.questions}
      extraction={extraction}
      answers={answers}
      setAnswer={(id, value) =>
        setAnswers((current) => ({ ...current, [id]: value }))
      }
      onSubmit={() =>
        onSubmit(answers, {
          items: extraction.items,
          safety_concern: extraction.safety_concern,
        })
      }
      onBack={() => setExtraction(null)}
      submitting={submitting}
      error={error}
    />
  );
}
