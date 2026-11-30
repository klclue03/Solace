import { useState } from "react";
import ScaleQuestion from "../components/ScaleQuestion";

export default function QuestionsScreen({
  questions,
  onSubmit,
  onBack,
  submitting = false,
  error = null,
}) {
  const [answers, setAnswers] = useState({});

  function handleChange(id, value) {
    setAnswers((current) => ({ ...current, [id]: value }));
  }

  function handleSubmit(event) {
    event.preventDefault();
    onSubmit(answers);
  }

  const answered = questions.filter((q) => answers[q.id] !== undefined).length;
  const complete = answered === questions.length;

  return (
    <form className="screen questions-screen" onSubmit={handleSubmit}>
      <header className="questions-header">
        <button type="button" className="link back" onClick={onBack}>
          ← Back
        </button>
        <h1>How are you doing?</h1>
        <p>
          Answer each question for a typical day or week. There are no right or
          wrong answers.
        </p>
      </header>

      <div className="progress" aria-live="polite">
        <div className="progress-bar">
          <div
            className="progress-fill"
            style={{ width: `${(answered / questions.length) * 100}%` }}
          />
        </div>
        <span>
          {answered} of {questions.length} answered
        </span>
      </div>

      {questions.map((question, index) => (
        <ScaleQuestion
          key={question.id}
          number={index + 1}
          question={question}
          value={answers[question.id]}
          onChange={handleChange}
        />
      ))}

      {error && <p className="status error">{error}</p>}

      <button
        type="submit"
        className="primary"
        disabled={!complete || submitting}
      >
        {submitting ? "Calculating…" : "See my results"}
      </button>
      {!complete && (
        <p className="hint">
          Answer all {questions.length} questions to see your results.
        </p>
      )}
    </form>
  );
}
