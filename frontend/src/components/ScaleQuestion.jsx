import { useId } from "react";
import "./ScaleQuestion.css";

function optionsFor(question, extra) {
  const count = question.max - question.min + 1;
  const options = Array.from({ length: count }, (_, i) => question.min + i);
  if (extra != null && !options.includes(extra)) {
    options.push(extra);
    options.sort((a, b) => a - b);
  }
  return options;
}

export default function ScaleQuestion({
  id,
  number,
  question,
  value,
  onChange,
  extraOption,
  children,
}) {
  const options = optionsFor(question, extraOption);
  const labelId = useId();
  return (
    <div
      id={id}
      className="question"
      role="radiogroup"
      aria-labelledby={labelId}
    >
      <p className="question-label">
        {number != null && <span className="question-number">{number}</span>}
        <span id={labelId}>{question.question}</span>
      </p>
      {children}
      <div
        className={options.length > 7 ? "scale wide" : "scale"}
        style={{ "--options": options.length }}
      >
        {options.map((option) => (
          <label
            key={option}
            className={value === option ? "option selected" : "option"}
          >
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
    </div>
  );
}
