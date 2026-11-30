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
  number,
  question,
  value,
  onChange,
  extraOption,
  children,
}) {
  return (
    <fieldset className="question">
      <legend>
        {number != null && <span className="question-number">{number}</span>}
        {question.question}
      </legend>
      {children}
      <div className="scale">
        {optionsFor(question, extraOption).map((option) => (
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
    </fieldset>
  );
}
