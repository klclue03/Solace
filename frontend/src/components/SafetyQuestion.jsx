import { useId } from "react";
import SupportMessage from "./SupportMessage";
import "./ScaleQuestion.css";

const ANSWERS = [
  ["yes", "Yes"],
  ["no", "No"],
];

export default function SafetyQuestion({ safetyQuestion, answer, onAnswer }) {
  const labelId = useId();
  return (
    <div className="question" role="radiogroup" aria-labelledby={labelId}>
      <p className="question-label">
        <span id={labelId}>{safetyQuestion.question}</span>
      </p>
      <p className="hint">{safetyQuestion.note}</p>
      <div className="scale" style={{ "--options": ANSWERS.length }}>
        {ANSWERS.map(([value, label]) => (
          <label
            key={value}
            className={answer === value ? "option selected" : "option"}
          >
            <input
              type="radio"
              name="safety-question"
              value={value}
              checked={answer === value}
              onChange={() => onAnswer(value)}
            />
            {label}
          </label>
        ))}
      </div>
      {answer === "yes" && <SupportMessage support={safetyQuestion.support} />}
    </div>
  );
}
