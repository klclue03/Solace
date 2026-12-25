import { useEffect, useState } from "react";
import { getDailyQuote } from "../api";
import "./DailyQuote.css";

// Hidden until the quote arrives, or if quotes aren't set up on the server.
export default function DailyQuote() {
  const [data, setData] = useState(null);

  useEffect(() => {
    let cancelled = false;
    getDailyQuote().then((result) => !cancelled && setData(result));
    return () => {
      cancelled = true;
    };
  }, []);

  const quote = data?.quote;
  if (!quote) return null;
  return (
    <figure className="daily-quote">
      <span className="daily-quote-label">Today's quote</span>
      <blockquote>{quote.quote}</blockquote>
      <figcaption>
        {quote.author && (
          <span className="daily-quote-author">
            — {quote.author}
            {quote.work && <cite>, {quote.work}</cite>}
          </span>
        )}
        <span className="daily-quote-source">
          Quote from{" "}
          <a href={data.source_url} target="_blank" rel="noreferrer">
            {data.source}
          </a>
        </span>
      </figcaption>
    </figure>
  );
}
