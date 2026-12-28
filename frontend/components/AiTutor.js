"use client";

// Student-facing AI tutor chat, shown in the right panel. Students can ask
// anything; answers come only from the material of their courses and list the
// pages they used, or say plainly that the material does not cover it.

import { useEffect, useRef, useState } from "react";
import { askTutor } from "../lib/api";
import { FormattedText } from "./FormattedText";
import { EmptyState } from "./ui";

const HISTORY_TURNS = 6;

/** Chat with the tutor about any of the student's courses. */
export function AiTutor({ studentId, token }) {
  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const thread = useRef(null);

  // Keep the newest message in view.
  useEffect(() => {
    thread.current?.scrollTo({ top: thread.current.scrollHeight });
  }, [turns, loading, error]);

  /** Show the question at once, then add the reply; on failure, put the question back in the box. */
  async function ask(event) {
    event.preventDefault();
    const text = question.trim();
    if (!text || loading) return;
    const history = turns.slice(-HISTORY_TURNS).map(({ role, content }) => ({ role, content }));
    const asked = [...turns, { role: "student", content: text }];
    setTurns(asked);
    setQuestion("");
    setLoading(true);
    setError("");
    try {
      const reply = await askTutor({ studentId, token, question: text, history });
      setTurns([...asked, { role: "tutor", content: reply.answer, supported: reply.supported, sources: reply.sources }]);
    } catch (requestError) {
      setTurns(turns);
      setQuestion(text);
      setError(requestError instanceof TypeError
        ? "Can't reach the tutor. Check that the backend is running."
        : requestError.message);
    } finally {
      setLoading(false);
    }
  }

  /** Send on Enter; Shift+Enter adds a line. */
  function sendOnEnter(event) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) ask(event);
  }

  return (
    <div className="tutor-chat">
      <div className="tutor-thread" ref={thread} role="log">
        {turns.length === 0 && <EmptyState>Ask anything about your courses. Answers come only from your course material, with the pages they use.</EmptyState>}
        {turns.map((turn, index) => <TutorTurn key={index} turn={turn} />)}
        {loading && <p className="tutor-turn is-tutor"><span className="spinner" aria-hidden="true" />Thinking…</p>}
        {error && <div className="notice error-notice" role="alert">{error}</div>}
      </div>
      <form className="tutor-form" onSubmit={ask}>
        <textarea
          aria-label="Your question"
          maxLength={1000}
          onChange={(event) => setQuestion(event.target.value)}
          onKeyDown={sendOnEnter}
          placeholder="Ask a question"
          rows={2}
          value={question}
        />
        <button className="quiz-primary-button" disabled={loading || !question.trim()} type="submit">Send</button>
      </form>
    </div>
  );
}

/** One chat message; tutor messages also show their sources. */
function TutorTurn({ turn }) {
  if (turn.role === "student") {
    return <p className="tutor-turn is-student">{turn.content}</p>;
  }
  return (
    <div className="tutor-turn is-tutor">
      {!turn.supported && <p className="tutor-unsupported">Not covered by your course material</p>}
      <div className="quiz-explanation"><FormattedText text={turn.content} /></div>
      {turn.sources.map((source) => (
        <details className="item-meta tutor-source" key={`${source.filename}:${source.page}`}>
          <summary>Source: {source.filename} · Page {source.page}</summary>
          “{source.quote}”
        </details>
      ))}
    </div>
  );
}
