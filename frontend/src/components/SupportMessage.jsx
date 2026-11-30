export default function SupportMessage({ support }) {
  if (!support) return null;
  return (
    <p
      className={`support ${support.level}`}
      role={support.level === "crisis" ? "alert" : undefined}
    >
      {support.message}
    </p>
  );
}
