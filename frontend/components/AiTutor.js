"use client";

// Student-facing AI tutor chat, shown in the right panel. Answers are grounded
// in the uploaded course material and list the pages they came from. Says so
// plainly when the material does not cover a question.

import { useEffect, useRef, useState } from "react";
import { askTutor } from "../lib/api";
import { FormattedText } from "./FormattedText";
import { EmptyState } from "./ui";

const HISTORY_TURNS = 6;

/** Chat about one course topic; changing the course or topic starts a new chat. */
export function AiTutor({ studentId, token, courses }) {
  const [courseId, setCourseId] = useState(courses[0]?._id || "");
  const course = courses.find((item) => item._id === courseId);
  const [topic, setTopic] = useState(course?.topics?.[0] || "");
  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const thread = useRef(null);

  // Keep the newest message in view.
  useEffect(() => {
    thread.current?.scrollTo({ top: thread.current.scrollHeight });
  }, [turns, loading, error]);

  /** Switch topic and start a new chat. */
  function chooseTopic(nextTopic) {
    setTopic(nextTopic);
    setTurns([]);
    setError("");
  }

  /** Switch course and start a new chat on its first topic. */
  function chooseCourse(nextId) {
    setCourseId(nextId);
    chooseTopic(courses.find((item) => item._id === nextId)?.topics?.[0] || "");
  }

  /** Show the question at once, then add the reply; on failure, put the question back in the box. */
  async function ask(event) {
    event.preventDefault();
    const text = question.trim();
    if (!text || !topic || loading) return;
    const history = turns.slice(-HISTORY_TURNS).map(({ role, content }) => ({ role, content }));
    const asked = [...turns, { role: "student", content: text }];
    setTurns(asked);
    setQuestion("");
    setLoading(true);
    setError("");
    try {
      const reply = await askTutor({ studentId, token, courseId, topic, question: text, history });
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

  if (courses.length === 0) return <EmptyState>The tutor needs a course. None are available to you yet.</EmptyState>;
  return (
    <div className="tutor-chat">
      <div className="tutor-context">
        <select aria-label="Course" value={courseId} onChange={(event) => chooseCourse(event.target.value)} disabled={loading}>
          {courses.map((item) => <option key={item._id} value={item._id}>{item.name}</option>)}
        </select>
        <select aria-label="Topic" value={topic} onChange={(event) => chooseTopic(event.target.value)} disabled={loading}>
          {(course?.topics || []).map((item) => <option key={item} value={item}>{item}</option>)}
        </select>
      </div>
      <div className="tutor-thread" ref={thread} role="log">
        {turns.length === 0 && <EmptyState>Ask anything about {topic || "a topic"}. Answers come only from your course material, with the pages they use.</EmptyState>}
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
          placeholder={topic ? `Ask about ${topic}` : "Choose a topic first"}
          rows={2}
          value={question}
        />
        <button className="quiz-primary-button" disabled={loading || !question.trim() || !topic} type="submit">Send</button>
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
