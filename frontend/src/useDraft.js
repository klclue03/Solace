import { useEffect, useState } from "react";
import { readDraft, writeDraft } from "./storage";

// useState that is also kept as a draft (see storage.js), so it comes back after a refresh.
// `isValid` can reject a saved draft that no longer fits, e.g. after the prompts changed.
// Without a key it behaves like plain useState.
export default function useDraft(key, initial, isValid = () => true) {
  const [value, setValue] = useState(() => {
    const saved = key ? readDraft(key) : null;
    if (saved != null && isValid(saved)) return saved;
    return typeof initial === "function" ? initial() : initial;
  });

  useEffect(() => {
    if (key) writeDraft(key, value);
  }, [key, value]);

  return [value, setValue];
}
