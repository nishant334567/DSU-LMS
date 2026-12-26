"use client";

// Student-facing AI tutor: ask questions about a course topic and get answers
// grounded in the uploaded material, with the pages they came from. Says so
// plainly when the material does not cover a question.

import { useState } from "react";
import { askTutor } from "../lib/api";
import { FormattedText } from "./FormattedText";
import { Card, SectionHeader } from "./ui";

const HISTORY_TURNS = 6;

export function AiTutor({ studentId, token, courses }) {
  const [courseId, setCourseId] = useState(courses[0]?._id || "");
  const course = courses.find((item) => item._id === courseId);
  const [topic, setTopic] = useState(course?.topics?.[0] || "");
  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  function chooseCourse(nextId) {
    setCourseId(nextId);
    setTopic(courses.find((item) => item._id === nextId)?.topics?.[0] || "");
    setTurns([]);
  }

  function chooseTopic(nextTopic) {
    setTopic(nextTopic);
    setTurns([]);
  }

  async function ask(event) {
    event.preventDefault();
    const text = question.trim();
    if (!text || !topic) return;
    setLoading(true);
    setError("");
    try {
      const history = turns.slice(-HISTORY_TURNS).map(({ role, content }) => ({ role, content }));
      const reply = await askTutor({ studentId, token, courseId, topic, question: text, history });
      setTurns((current) => [
        ...current,
        { role: "student", content: text },
        { role: "tutor", content: reply.answer, supported: reply.supported, sources: reply.sources },
      ]);
      setQuestion("");
    } catch (requestError) {
      setError(requestError instanceof TypeError
        ? "Can't reach the tutor. Check that the backend is running."
        : requestError.message);
    } finally {
      setLoading(false);
    }
  }

  if (courses.length === 0) return null;
  return (
    <Card className="quiz-card">
      <SectionHeader eyebrow="AI TUTOR" title="Ask about a topic" description="Answers come only from your course material, with the pages they use." />
      <div className="profile-fields">
        <label>
          Course
          <select value={courseId} onChange={(event) => chooseCourse(event.target.value)} disabled={loading}>
            {courses.map((item) => <option key={item._id} value={item._id}>{item.name}</option>)}
          </select>
        </label>
        <label>
          Topic
          <select value={topic} onChange={(event) => chooseTopic(event.target.value)} disabled={loading}>
            {(course?.topics || []).map((item) => <option key={item} value={item}>{item}</option>)}
          </select>
        </label>
      </div>
      {turns.length > 0 && (
        <div className="tutor-thread">
          {turns.map((turn, index) => <TutorTurn key={index} turn={turn} />)}
        </div>
      )}
      {error && <div className="notice error-notice" role="alert">{error}</div>}
      <form className="tutor-form" onSubmit={ask}>
        <textarea
          aria-label="Your question"
          maxLength={1000}
          onChange={(event) => setQuestion(event.target.value)}
          placeholder={topic ? `Ask something about ${topic}` : "Choose a topic first"}
          rows={2}
          value={question}
        />
        <button className="quiz-primary-button" disabled={loading || !question.trim() || !topic} type="submit">
          {loading ? "Thinking…" : "Ask"}
        </button>
      </form>
    </Card>
  );
}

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
