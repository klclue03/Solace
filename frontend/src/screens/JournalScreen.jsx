import { useEffect, useState } from "react";
import { extractJournal, getConsents } from "../api";
import useDraft from "../useDraft";
import FormFooter from "../components/FormFooter";
import Gears from "../components/Gears";
import SafetyQuestion from "../components/SafetyQuestion";
import ScaleQuestion from "../components/ScaleQuestion";
import SupportMessage from "../components/SupportMessage";

const MAX_CHARS = 10_000;

function WriteStep({
  prompts,
  privacyNotice,
  entries,
  setEntries,
  canShare,
  share,
  setShare,
  onAnalyse,
  onBack,
  busy,
  error,
}) {
  const hasText = entries.some((entry) => entry.trim());
  const aiReading = busy && canShare && share;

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

      {canShare && (
        <label className="checkbox share-journal">
          <input
            type="checkbox"
            checked={share}
            onChange={(event) => setShare(event.target.checked)}
          />
          <span>
            Let the AI on Solace's server read this entry's full text, to help
            fill in your answers and personalise your ideas. Solace won't save
            it.
          </span>
        </label>
      )}

      <FormFooter
        error={error}
        hint={
          (!hasText &&
            "Write something for at least one prompt to continue.") ||
          (aiReading &&
            "The AI is reading it too, which can take up to a minute.") ||
          "Next, you'll check the answers Solace found in your journal before anything is saved."
        }
      >
        <button
          type="submit"
          className={aiReading ? "primary ai-reading" : "primary"}
          disabled={!hasText || busy}
        >
          {aiReading && <Gears />}
          {busy ? "Reading your journal…" : "Continue"}
        </button>
      </FormFooter>
    </form>
  );
}

function ReviewStep({
  questions,
  extraction,
  answers,
  setAnswer,
  safetyAnswer,
  setSafetyAnswer,
  onSubmit,
  onBack,
  submitting,
  error,
}) {
  const byId = Object.fromEntries(questions.map((q) => [q.id, q]));
  const found = extraction.found.map((id) => byId[id]);
  const unclear = extraction.unclear.map((id) => byId[id]);
  const complete =
    questions.every((q) => answers[q.id] !== undefined) &&
    (!extraction.safety_question || safetyAnswer !== null);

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

      {extraction.safety_question && (
        <SafetyQuestion
          safetyQuestion={extraction.safety_question}
          answer={safetyAnswer}
          onAnswer={setSafetyAnswer}
        />
      )}

      {found.length > 0 && (
        <section className="journal-section">
          <header>
            <h2>From your journal</h2>
            <p>
              We read these from what you wrote. Change any that don't look
              right.
            </p>
          </header>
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
                {info.reader === "ai" && (
                  <p className="hint">Read by the AI. Check it's right.</p>
                )}
              </ScaleQuestion>
            );
          })}
        </section>
      )}

      {unclear.length > 0 && (
        <section className="journal-section">
          <header>
            <h2>A few more questions</h2>
            <p>Your journal didn't cover these clearly.</p>
          </header>
          {unclear.map((question) => {
            const info = extraction.items[question.id];
            const suggested =
              info.value != null ? Math.round(info.value * 10) / 10 : null;
            const using =
              suggested != null && answers[question.id] === suggested;
            return (
              <ScaleQuestion
                key={question.id}
                question={question}
                value={answers[question.id]}
                onChange={setAnswer}
                extraOption={using ? suggested : undefined}
              >
                {suggested != null && (
                  <div className="suggestion">
                    <p className="hint">
                      Your journal might suggest about {suggested} (“
                      {info.evidence}”).
                    </p>
                    <button
                      type="button"
                      className="link"
                      disabled={using}
                      onClick={() => setAnswer(question.id, suggested)}
                    >
                      {using ? "Using this" : `Use ${suggested}`}
                    </button>
                  </div>
                )}
              </ScaleQuestion>
            );
          })}
        </section>
      )}

      <FormFooter
        error={error}
        hint={!complete && "Answer every question above to see your results."}
      >
        <button
          type="submit"
          className="primary"
          disabled={!complete || submitting}
        >
          {submitting ? "Calculating…" : "See my results"}
        </button>
      </FormFooter>
    </form>
  );
}

export default function JournalScreen({
  meta,
  onSubmit,
  onBack,
  submitting = false,
  error = null,
  draftKey = null,
}) {
  // Kept as drafts so a refresh doesn't lose them (see useDraft). A saved journal only
  // fits if the prompts are still the same number.
  const draft = (name) => draftKey && `${draftKey}.${name}`;
  const [entries, setEntries] = useDraft(
    draft("entries"),
    () => meta.journal_prompts.map(() => ""),
    (saved) =>
      Array.isArray(saved) && saved.length === meta.journal_prompts.length,
  );
  const [extraction, setExtraction] = useDraft(draft("extraction"), null);
  const [answers, setAnswers] = useDraft(draft("answers"), {});
  const [safetyAnswer, setSafetyAnswer] = useDraft(draft("safety"), null);
  const [busy, setBusy] = useState(false);
  const [extractError, setExtractError] = useState(null);
  const [canShare, setCanShare] = useState(false);
  const [share, setShare] = useDraft(draft("share"), true);

  useEffect(() => {
    let cancelled = false;
    getConsents()
      .then(
        (consents) =>
          !cancelled &&
          setCanShare(
            consents.ai_available && consents.ai_journal_text.granted,
          ),
      )
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, []);

  async function analyse() {
    setBusy(true);
    setExtractError(null);
    try {
      const result = await extractJournal(entries, canShare && share);
      const prefilled = Object.fromEntries(
        result.found.map((id) => [id, result.items[id].value]),
      );
      setExtraction(result);
      setAnswers(prefilled);
      setSafetyAnswer(null);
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
        canShare={canShare}
        share={share}
        setShare={setShare}
        onAnalyse={analyse}
        onBack={onBack}
        busy={busy}
        error={extractError}
      />
    );
  }

  const safetyConcern = extraction.safety_concern || safetyAnswer === "yes";

  return (
    <ReviewStep
      questions={meta.questions}
      extraction={extraction}
      answers={answers}
      setAnswer={(id, value) =>
        setAnswers((current) => ({ ...current, [id]: value }))
      }
      safetyAnswer={safetyAnswer}
      setSafetyAnswer={setSafetyAnswer}
      onSubmit={() =>
        onSubmit(
          answers,
          {
            items: extraction.items,
            safety_concern: extraction.safety_concern,
            safety_question_asked: Boolean(extraction.safety_question),
            safety_answer: safetyAnswer,
          },
          canShare && share && !safetyConcern ? entries : null,
        )
      }
      onBack={() => setExtraction(null)}
      submitting={submitting}
      error={error}
    />
  );
}
