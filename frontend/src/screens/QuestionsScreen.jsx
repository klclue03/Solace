import { useEffect, useState } from "react";
import { getQuestions } from "../api";
import "./QuestionsScreen.css";

function optionsFor(question) {
  const count = question.max - question.min + 1;
  return Array.from({ length: count }, (_, i) => question.min + i);
}

function QuestionCard({ number, question, value, onChange }) {
  return (
    <fieldset className="question">
      <legend>
        <span className="question-number">{number}</span>
        {question.question}
      </legend>
      <div className="scale">
        {optionsFor(question).map((option) => (
          <label key={option} className={value === option ? "option selected" : "option"}>
            <input
              type="radio"
              name={question.id}
              value={option}
              checked={value === option}
              onChange={() => onChange(question.id, option)}
            />
            {option}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

export default function QuestionsScreen({ onSubmit, submitting = false, error = null }) {
  const [questions, setQuestions] = useState([]);
  const [loadError, setLoadError] = useState(null);
  const [answers, setAnswers] = useState({});

  useEffect(() => {
    let cancelled = false;
    getQuestions()
      .then((data) => !cancelled && setQuestions(data.questions))
      .catch((err) => !cancelled && setLoadError(err.message));
    return () => {
      cancelled = true;
    };
  }, []);

  function handleChange(id, value) {
    setAnswers((current) => ({ ...current, [id]: value }));
  }

  function handleSubmit(event) {
    event.preventDefault();
    onSubmit(answers);
  }

  if (loadError) {
    return <p className="status error">Couldn't load the questions: {loadError}</p>;
  }
  if (!questions.length) {
    return <p className="status">Loading questions…</p>;
  }

  const answered = questions.filter((q) => answers[q.id] !== undefined).length;
  const complete = answered === questions.length;

  return (
    <form className="questions-screen" onSubmit={handleSubmit}>
      <header className="questions-header">
        <h1>How are you doing?</h1>
        <p>Answer each question for a typical day or week. There are no right or wrong answers.</p>
      </header>

      <div className="progress" aria-live="polite">
        <div className="progress-bar">
          <div className="progress-fill" style={{ width: `${(answered / questions.length) * 100}%` }} />
        </div>
        <span>
          {answered} of {questions.length} answered
        </span>
      </div>

      {questions.map((question, index) => (
        <QuestionCard
          key={question.id}
          number={index + 1}
          question={question}
          value={answers[question.id]}
          onChange={handleChange}
        />
      ))}

      {error && <p className="status error">{error}</p>}

      <button type="submit" className="submit" disabled={!complete || submitting}>
        {submitting ? "Calculating…" : "See my results"}
      </button>
      {!complete && (
        <p className="hint">Answer all {questions.length} questions to see your results.</p>
      )}
    </form>
  );
}
