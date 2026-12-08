import { questionAnchor } from "../format";
import "./SurveyRails.css";

function jumpTo(id) {
  const target = document.getElementById(questionAnchor(id));
  if (!target) return;
  const smooth = !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  target.scrollIntoView({
    behavior: smooth ? "smooth" : "auto",
    block: "center",
  });
  const input =
    target.querySelector("input:checked") || target.querySelector("input");
  input?.focus({ preventScroll: true });
}

export function ProgressRail({ answered, total }) {
  const percent = Math.round((answered / total) * 100);
  return (
    <aside className="side-rail left" aria-label="Survey progress">
      <p className="rail-title">Progress</p>
      <div className="rail-body">
        <div className="rail-track" aria-hidden="true">
          <div className="rail-fill" style={{ height: `${percent}%` }} />
        </div>
        <div className="rail-count">
          <span className="rail-number">{answered}</span>
          <span className="rail-of">of {total}</span>
          <span className="rail-percent">{percent}%</span>
        </div>
      </div>
    </aside>
  );
}

export function QuestionRail({ questions, answers }) {
  const next = questions.find((q) => answers[q.id] === undefined);
  return (
    <nav className="side-rail right" aria-label="Jump to a question">
      <p className="rail-title">Questions</p>
      <ol className="rail-dots">
        {questions.map((question, index) => {
          const done = answers[question.id] !== undefined;
          const classes = [
            "rail-dot",
            done && "done",
            question === next && "next",
          ];
          return (
            <li key={question.id}>
              <button
                type="button"
                className={classes.filter(Boolean).join(" ")}
                onClick={() => jumpTo(question.id)}
                aria-label={`Question ${index + 1}${done ? ", answered" : ""}`}
              >
                {index + 1}
              </button>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
