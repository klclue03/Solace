export const capitalize = (text) =>
  text.charAt(0).toUpperCase() + text.slice(1);

export const formatDate = (iso) =>
  iso
    ? new Date(iso).toLocaleString(undefined, {
        dateStyle: "medium",
        timeStyle: "short",
      })
    : "";

export function changesBetween(before, after) {
  if (!before || !after) return null;
  return {
    overall: after.overall - before.overall,
    rest: after.rest - before.rest,
    subscores: Object.fromEntries(
      Object.entries(after.subscores)
        .filter(([dimension]) => dimension in before.subscores)
        .map(([dimension, value]) => [
          dimension,
          value - before.subscores[dimension],
        ]),
    ),
  };
}

export const questionAnchor = (id) => `question-${id}`;
