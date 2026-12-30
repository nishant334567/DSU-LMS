// Rendering of model-written text.

/** Show text with its fenced code blocks as preformatted code. */
export function FormattedText({ text }) {
  if (!text) return null;
  const parts = String(text).split(/(```(?:\w+)?\n?[\s\S]*?```)/g);
  return parts.map((part, index) => {
    const match = part.match(/^```(?:\w+)?\n?([\s\S]*?)```$/);
    if (match) {
      return (
        <pre className="quiz-code" key={index}>
          <code>{match[1].replace(/\n$/, "")}</code>
        </pre>
      );
    }
    return part ? <span key={index}>{part}</span> : null;
  });
}
