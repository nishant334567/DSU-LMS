"use client";

// Faculty review of the questions generated from one document.

import { useEffect, useState } from "react";
import { approveAllQuestions, fetchDocumentQuestions, updateQuestion } from "../lib/api";
import { FormattedText } from "./FormattedText";
import { Badge, Card, EmptyState, ErrorNotice, SectionHeader } from "./ui";

const DIFFICULTIES = ["easy", "medium", "hard"];

/** Return an option's letter. */
const optionLetter = (index) => String.fromCharCode(65 + index);

/** The document's question list, with approve all. */
export function QuestionReview({ course, document, token, onBack }) {
  const [questions, setQuestions] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const pending = (questions || []).filter((question) => question.review_status === "pending").length;

  useEffect(() => {
    const controller = new AbortController();
    fetchDocumentQuestions(token, course._id, document.document_id, controller.signal)
      .then(setQuestions)
      .catch((err) => {
        if (!controller.signal.aborted) setError(err.message);
      });
    return () => controller.abort();
  }, [course._id, document.document_id, token]);

  /** Run one request at a time, showing its error; returns whether it succeeded. */
  async function run(action) {
    setBusy(true);
    setError("");
    try {
      await action();
      return true;
    } catch (err) {
      setError(err.message);
      return false;
    } finally {
      setBusy(false);
    }
  }

  /** Approve every pending question. */
  const approveAll = () => run(async () => setQuestions(await approveAllQuestions(token, course._id, document.document_id)));

  /** Save changes to one question and show the result. */
  const saveQuestion = (questionId, changes) => run(async () => {
    const saved = await updateQuestion(token, course._id, questionId, changes);
    setQuestions((current) => current.map((question) => (question._id === questionId ? saved : question)));
  });

  return (
    <Card>
      <button className="quiz-secondary-button" onClick={onBack} type="button">← Back to documents</button>
      <SectionHeader
        eyebrow="QUESTION REVIEW"
        title={document.filename}
        description="Students only see questions you approve."
        aside={<button className="quiz-primary-button" disabled={busy || pending === 0} onClick={approveAll} type="button">Approve all pending ({pending})</button>}
      />
      <ErrorNotice>{error}</ErrorNotice>
      {!questions && !error && <EmptyState>Loading questions…</EmptyState>}
      {questions?.length === 0 && <EmptyState>No questions have been generated from this document yet.</EmptyState>}
      {questions?.map((question) => (
        <QuestionCard key={question._id} question={question} busy={busy} onSave={(changes) => saveQuestion(question._id, changes)} />
      ))}
    </Card>
  );
}

/** One question with its answer, source and review actions, or its edit form. */
function QuestionCard({ question, busy, onSave }) {
  const [editing, setEditing] = useState(false);

  if (editing) {
    return (
      <QuestionForm
        question={question}
        busy={busy}
        onCancel={() => setEditing(false)}
        onSave={async (changes) => {
          if (await onSave(changes)) setEditing(false);
        }}
      />
    );
  }

  return (
    <article className="review-question">
      <div className="course-item-row">
        <p className="item-meta">{question.topic} · {question.difficulty} · Page {question.source_page}</p>
        <Badge>{question.review_status}</Badge>
      </div>
      <div className="review-text"><FormattedText text={question.question_text} /></div>
      <ol className="review-options">
        {question.options.map((option, index) => (
          <li className={index === question.correct_option ? "is-correct" : ""} key={index}>
            <FormattedText text={option} />{index === question.correct_option && " ✓"}
          </li>
        ))}
      </ol>
      <div className="quiz-explanation"><FormattedText text={question.explanation} /></div>
      <details className="item-meta"><summary>Source passage</summary>{question.source_quote}</details>
      <div className="review-actions">
        <button className="course-edit-button" disabled={busy} onClick={() => setEditing(true)} type="button">Edit</button>
        {question.review_status !== "approved" && (
          <button className="course-edit-button" disabled={busy} onClick={() => onSave({ review_status: "approved" })} type="button">Approve</button>
        )}
        {question.review_status !== "rejected" && (
          <button className="course-edit-button" disabled={busy} onClick={() => onSave({ review_status: "rejected" })} type="button">Reject</button>
        )}
      </div>
    </article>
  );
}

/** Edit form for a question's text, options, correct answer, difficulty and explanation. */
function QuestionForm({ question, busy, onCancel, onSave }) {
  const [draft, setDraft] = useState({
    question_text: question.question_text,
    options: question.options,
    correct_option: question.correct_option,
    difficulty: question.difficulty,
    explanation: question.explanation,
  });
  /** Update some of the draft's fields. */
  const change = (fields) => setDraft((current) => ({ ...current, ...fields }));

  /** Save the draft. */
  function handleSubmit(event) {
    event.preventDefault();
    onSave(draft);
  }

  return (
    <form className="review-question profile-form profile-fields" onSubmit={handleSubmit}>
      <label className="is-wide">
        Question
        <textarea rows={3} required value={draft.question_text} onChange={(event) => change({ question_text: event.target.value })} />
      </label>
      {draft.options.map((option, index) => (
        <label key={index}>
          Option {optionLetter(index)}
          <textarea
            rows={2}
            required
            value={option}
            onChange={(event) => change({ options: draft.options.map((old, i) => (i === index ? event.target.value : old)) })}
          />
        </label>
      ))}
      <label>
        Correct option
        <select value={draft.correct_option} onChange={(event) => change({ correct_option: Number(event.target.value) })}>
          {draft.options.map((_, index) => <option key={index} value={index}>{optionLetter(index)}</option>)}
        </select>
      </label>
      <label>
        Difficulty
        <select value={draft.difficulty} onChange={(event) => change({ difficulty: event.target.value })}>
          {DIFFICULTIES.map((difficulty) => <option key={difficulty} value={difficulty}>{difficulty}</option>)}
        </select>
      </label>
      <label className="is-wide">
        Explanation
        <textarea rows={3} required value={draft.explanation} onChange={(event) => change({ explanation: event.target.value })} />
      </label>
      <div className="review-actions is-wide">
        <button className="quiz-primary-button" disabled={busy} type="submit">Save</button>
        <button className="quiz-secondary-button" disabled={busy} onClick={onCancel} type="button">Cancel</button>
      </div>
    </form>
  );
}
