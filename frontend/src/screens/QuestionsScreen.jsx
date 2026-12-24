import useDraft from "../useDraft";
import FormFooter from "../components/FormFooter";
import ScaleQuestion from "../components/ScaleQuestion";
import { ProgressRail, QuestionRail } from "../components/SurveyRails";
import { questionAnchor } from "../format";

export default function QuestionsScreen({
  questions,
  onSubmit,
  onBack,
  submitting = false,
  error = null,
  draftKey = null,
}) {
  const [answers, setAnswers] = useDraft(draftKey && `${draftKey}.answers`, {});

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
      <header>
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

      <ProgressRail answered={answered} total={questions.length} />
      <QuestionRail questions={questions} answers={answers} />

      {questions.map((question, index) => (
        <ScaleQuestion
          key={question.id}
          id={questionAnchor(question.id)}
          number={index + 1}
          question={question}
          value={answers[question.id]}
          onChange={handleChange}
        />
      ))}

      <FormFooter
        error={error}
        hint={
          !complete &&
          `Answer all ${questions.length} questions to see your results.`
        }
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
