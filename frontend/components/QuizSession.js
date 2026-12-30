"use client";

// The quiz's question and feedback screens.

import { useState } from "react";
import { formatMastery } from "../lib/format";
import { FormattedText } from "./FormattedText";

/** The current question with its answer options. */
export function QuizQuestion({ question, loading, onSubmit, onExit }) {
  const [selectedOption, setSelectedOption] = useState(null);
  return (
    <>
      <div className="quiz-question" role="heading" aria-level={3}>
        <FormattedText text={question.question_text} />
      </div>
      <p className="item-meta">Source: {question.source.filename} · Page {question.source.page}</p>
      <fieldset className="quiz-options" disabled={loading}>
        <legend className="sr-only">Choose one answer</legend>
        {question.options.map((option, index) => (
          <label className={`quiz-option${selectedOption === index ? " is-selected" : ""}`} key={index}>
            <input
              checked={selectedOption === index}
              name="quiz-answer"
              onChange={() => setSelectedOption(index)}
              type="radio"
              value={index}
            />
            <span className="quiz-option-letter">{String.fromCharCode(65 + index)}</span>
            <span className="quiz-option-text"><FormattedText text={option} /></span>
          </label>
        ))}
      </fieldset>
      <div className="quiz-actions">
        <button className="quiz-secondary-button" onClick={onExit} type="button">Exit quiz</button>
        <button
          className="quiz-primary-button"
          disabled={selectedOption === null || loading}
          onClick={() => onSubmit(selectedOption)}
          type="button"
        >
          {loading ? "Checking…" : "Submit answer"}
        </button>
      </div>
    </>
  );
}

/** Whether the answer was right and why, then the way on or the final result. */
export function QuizFeedback({ feedback, onNext, onExit }) {
  return (
    <div className="quiz-feedback">
      <p className={`quiz-result${feedback.is_correct ? " is-correct" : " is-incorrect"}`}>
        {feedback.is_correct ? "Correct" : "Not quite"}
      </p>
      <div className="quiz-explanation"><FormattedText text={feedback.explanation} /></div>
      {feedback.source && (
        <p className="item-meta">
          Source: {feedback.source.filename} · Page {feedback.source.page}
          <br />“{feedback.source.quote}”
        </p>
      )}
      {feedback.status === "completed" ? (
        <div className="quiz-completion">
          <p>
            Quiz complete: {feedback.correctAnswers} of {feedback.answeredCount} correct.
            {feedback.final_mastery != null && (
              <> Topic mastery {formatMastery(feedback.initial_mastery)} → {formatMastery(feedback.final_mastery)}.</>
            )}
          </p>
          <button className="quiz-primary-button" onClick={onExit} type="button">Choose another topic</button>
        </div>
      ) : (
        <button className="quiz-primary-button" onClick={onNext} type="button">Continue to next question</button>
      )}
    </div>
  );
}
