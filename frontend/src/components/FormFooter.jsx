export default function FormFooter({ hint, error, children }) {
  return (
    <footer className="form-footer">
      {error && <p className="status error">{error}</p>}
      <div className="form-footer-row">
        {hint && <p className="hint">{hint}</p>}
        {children}
      </div>
    </footer>
  );
}
