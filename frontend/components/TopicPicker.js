"use client";

// Dialog for choosing a quiz topic.

import { useEffect, useId, useRef, useState } from "react";
import { formatMastery } from "../lib/format";
import { ErrorNotice } from "./ui";

/** Modal list of a course's topics; picking one starts its quiz, or resumes the one in progress. */
export function TopicPicker({ course, progress, isSaved, loading, error, onPick, onClose }) {
  const dialog = useRef(null);
  const titleId = useId();
  const [pickedTopic, setPickedTopic] = useState(null);

  useEffect(() => {
    if (!dialog.current.open) dialog.current.showModal();
  }, []);

  /** Close now rather than on the dialog's close event, which can arrive after the picker is reopened. */
  function close() {
    dialog.current.close();
    onClose();
  }

  /** Remember the picked topic, to mark it as loading, and open its quiz. */
  function pick(topic) {
    setPickedTopic(topic);
    onPick(topic);
  }

  return (
    <dialog
      aria-labelledby={titleId}
      className="topic-picker"
      onClick={(event) => event.target === dialog.current && close()}
      onClose={() => dialog.current && onClose()}
      ref={dialog}
    >
      <div className="topic-picker-body">
        <div className="topic-picker-header">
          <div>
            <h2 id={titleId}>Choose a topic</h2>
            <p className="item-meta">{course.name} · {course.code}</p>
          </div>
          <button aria-label="Close" className="side-panel-toggle" onClick={close} type="button">×</button>
        </div>
        <ErrorNotice>{error}</ErrorNotice>
        <ul className="topic-picker-list">
          {course.topics.map((topic) => {
            const action = isSaved(topic) ? "Resume" : "Start";
            const row = progress.find((item) => item.course_id === course._id && item.topic === topic);
            const latest = row?.latest_result;
            const details = [
              latest && `Last score ${latest.correct_answers}/${latest.total_questions}`,
              row?.mastery != null && `${formatMastery(row.mastery)} mastery`,
            ].filter(Boolean);
            return (
              <li className="topic-picker-row" key={topic}>
                <div>
                  <p className="course-name">{topic}</p>
                  {details.length > 0 && <span className="item-meta">{details.join(" · ")}</span>}
                </div>
                <button
                  aria-label={`${action} ${topic} quiz`}
                  className={action === "Resume" ? "quiz-primary-button" : "quiz-secondary-button"}
                  disabled={loading}
                  onClick={() => pick(topic)}
                  type="button"
                >
                  {loading && topic === pickedTopic ? "Loading…" : action}
                </button>
              </li>
            );
          })}
        </ul>
      </div>
    </dialog>
  );
}
