import logoMask from "../assets/logo-mask.png";
import sparkles from "../assets/logo-sparkles.png";
import wordmarkMask from "../assets/wordmark-mask.png";
import "./Logo.css";

export function Wordmark() {
  return (
    <span
      className="wordmark"
      role="img"
      aria-label="Solace"
      style={{ "--mask": `url(${wordmarkMask})` }}
    />
  );
}

export function FullLogo() {
  return (
    <span
      className="full-logo"
      role="img"
      aria-label="Solace wellbeing tracker"
    >
      <span
        className="full-logo-mark"
        style={{ "--mask": `url(${logoMask})` }}
      />
      <img src={sparkles} alt="" />
    </span>
  );
}
