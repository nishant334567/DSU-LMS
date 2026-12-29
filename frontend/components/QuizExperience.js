"use client";

import { useEffect, useState } from "react";
import {
  resumeQuizSession,
  startQuizSession,
  submitQuizAnswer,
} from "../lib/api";
import { formatMastery } from "../lib/format";
import { FormattedText } from "./FormattedText";
import { TopicPicker } from "./TopicPicker";
import { Card, SectionHeader } from "./ui";

const MAXIMUM_QUESTIONS = 5;

function sessionStorageKey(studentId, courseId, topic) {
  return `lena:quiz-session:${encodeURIComponent(studentId)}:${encodeURIComponent(courseId)}:${encodeURIComponent(topic)}`;
}

export function QuizExperience({ studentId, token, courses, progress, onComplete }) {
  const [quiz, setQuiz] = useState(null);
  const [selectedOption, setSelectedOption] = useState(null);
  const [feedback, setFeedback] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [storageWarning, setStorageWarning] = useState("");
  const [savedSessions, setSavedSessions] = useState({});
  const [pickerCourse, setPickerCourse] = useState(null);

  useEffect(() => {
    const sessions = {};
    try {
      courses.forEach((course) => {
        (course.topics || []).forEach((topic) => {
          const key = sessionStorageKey(studentId, course._id, topic);
          const sessionId = window.localStorage.getItem(key);
          if (sessionId) sessions[key] = sessionId;
        });
      });
      setSavedSessions(sessions);
    } catch {
      setStorageWarning("This browser could not read saved quiz sessions.");
    }
  }, [studentId, courses]);

  async function startQuiz(course, topic) {
    setLoading(true);
    setError("");
    setStorageWarning("");
    try {
      const session = await startQuizSession({
        studentId,
        token,
        courseId: course._id,
        topic,
        maximumQuestions: MAXIMUM_QUESTIONS,
      });
      const storageKey = sessionStorageKey(studentId, course._id, topic);
      try {
        window.localStorage.setItem(storageKey, session.session_id);
        setSavedSessions((current) => ({
          ...current,
          [storageKey]: session.session_id,
        }));
      } catch {
        setStorageWarning("The quiz started, but this browser could not save its session ID.");
      }
      setQuiz({
        sessionId: session.session_id,
        courseId: course._id,
        courseName: course.name,
        topic,
        question: session.question,
        questionNumber: session.question_number,
        maximumQuestions: session.maximum_questions,
        correctAnswers: session.correct_answers,
      });
      setPickerCourse(null);
      setSelectedOption(null);
      setFeedback(null);
    } catch (requestError) {
      setError(requestError instanceof TypeError
        ? "Can't reach the quiz service. Check that the backend is running."
        : requestError.message);
    } finally {
      setLoading(false);
    }
  }

  async function resumeQuiz(course, topic) {
    const storageKey = sessionStorageKey(studentId, course._id, topic);
    const sessionId = savedSessions[storageKey];
    if (!sessionId) return;

    setLoading(true);
    setError("");
    setStorageWarning("");
    try {
      const session = await resumeQuizSession(sessionId, studentId, token);
      setQuiz({
        sessionId: session.session_id,
        courseId: course._id,
        courseName: course.name,
        topic,
        question: session.question,
        questionNumber: session.question_number,
        maximumQuestions: session.maximum_questions,
        correctAnswers: session.correct_answers,
      });
      setPickerCourse(null);
      setSelectedOption(null);
      setFeedback(null);
    } catch (requestError) {
      // Offer Start instead: a finished or missing session can never be resumed.
      if (!(requestError instanceof TypeError)) {
        setSavedSessions((current) => ({ ...current, [storageKey]: undefined }));
      }
      setError(requestError instanceof TypeError
        ? "Can't reach the quiz service. Check that the backend is running."
        : requestError.message);
    } finally {
      setLoading(false);
    }
  }

  async function submitAnswer() {
    if (!quiz || selectedOption === null) return;
    setLoading(true);
    setError("");
    try {
      const result = await submitQuizAnswer(quiz.sessionId, {
        studentId,
        token,
        questionId: quiz.question.question_id,
        selectedOption,
      });
      if (result.status === "in_progress" && !result.next_question) {
        throw new Error("The quiz service did not return the next question.");
      }
      const correctAnswers = quiz.correctAnswers + Number(result.is_correct);
      setFeedback({
        ...result,
        answeredCount: quiz.questionNumber,
        correctAnswers,
      });
      if (result.status === "completed") {
        onComplete?.();
        try {
          const storageKey = sessionStorageKey(studentId, quiz.courseId, quiz.topic);
          window.localStorage.removeItem(storageKey);
          setSavedSessions((current) => {
            const next = { ...current };
            delete next[storageKey];
            return next;
          });
        } catch {
          setStorageWarning("Quiz completed, but its saved session ID could not be removed.");
        }
      }
    } catch (requestError) {
      setError(requestError instanceof TypeError
        ? "Can't reach the quiz service. Check that the backend is running."
        : requestError.message);
    } finally {
      setLoading(false);
    }
  }

  function showNextQuestion() {
    setQuiz((current) => ({
      ...current,
      question: feedback.next_question,
      questionNumber: current.questionNumber + 1,
      correctAnswers: feedback.correctAnswers,
    }));
    setSelectedOption(null);
    setFeedback(null);
  }

  function openPicker(course) {
    setError("");
    setPickerCourse(course);
  }

  function pickTopic(topic) {
    const isSaved = savedSessions[sessionStorageKey(studentId, pickerCourse._id, topic)];
    return (isSaved ? resumeQuiz : startQuiz)(pickerCourse, topic);
  }

  function exitQuiz() {
    setQuiz(null);
    setSelectedOption(null);
    setFeedback(null);
    setError("");
  }

  return (
    <Card className="quiz-card">
      <SectionHeader
        eyebrow="ADAPTIVE PRACTICE"
        title="Practice by topic"
        description="Try a short quiz tailored to your progress."
      />
      {error && !pickerCourse && <div className="notice error-notice" role="alert">{error}</div>}
      {storageWarning && <div className="notice" role="status">{storageWarning}</div>}

      {!quiz ? (
        courses.length === 0 ? (
          <p className="empty-state">No enrolled courses are available for quiz practice.</p>
        ) : (
          <div className="quiz-course-list">
            {courses.map((course) => (
              <div className="quiz-course" key={course._id}>
                <div>
                  <p className="quiz-course-title">{course.name}</p>
                  <p className="item-meta">{course.code}</p>
                </div>
                {course.topics?.length > 0 ? (
                  <button
                    aria-haspopup="dialog"
                    aria-label={`Take quiz for ${course.name}`}
                    className="quiz-primary-button"
                    onClick={() => openPicker(course)}
                    type="button"
                  >
                    Take quiz
                  </button>
                ) : (
                  <p className="item-meta">No topics available.</p>
                )}
              </div>
            ))}
            {pickerCourse && (
              <TopicPicker
                course={pickerCourse}
                error={error}
                isSaved={(topic) => Boolean(savedSessions[sessionStorageKey(studentId, pickerCourse._id, topic)])}
                loading={loading}
                onClose={() => {
                  setPickerCourse(null);
                  setError("");
                }}
                onPick={pickTopic}
                progress={progress}
              />
            )}
          </div>
        )
      ) : (
        <div className="quiz-session">
          <div className="quiz-session-meta">
            <span>{quiz.courseName} · {quiz.topic}</span>
            <span>Question {quiz.questionNumber} of {quiz.maximumQuestions}</span>
          </div>
          {!feedback ? (
            <>
              <div className="quiz-question" role="heading" aria-level={3}>
                <FormattedText text={quiz.question.question_text} />
              </div>
              {quiz.question.source && (
                <p className="item-meta">
                  Source: {quiz.question.source.filename} · Page {quiz.question.source.page}
                </p>
              )}
              <fieldset className="quiz-options" disabled={loading}>
                <legend className="sr-only">Choose one answer</legend>
                {quiz.question.options.map((option, index) => (
                  <label
                    className={`quiz-option${selectedOption === index ? " is-selected" : ""}`}
                    key={`${index}-${option}`}
                  >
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
                <button className="quiz-secondary-button" onClick={exitQuiz} type="button">
                  Exit quiz
                </button>
                <button
                  className="quiz-primary-button"
                  disabled={selectedOption === null || loading}
                  onClick={submitAnswer}
                  type="button"
                >
                  {loading ? "Checking…" : "Submit answer"}
                </button>
              </div>
            </>
          ) : (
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
                  <button className="quiz-primary-button" onClick={exitQuiz} type="button">
                    Choose another topic
                  </button>
                </div>
              ) : (
                <button className="quiz-primary-button" onClick={showNextQuestion} type="button">
                  Continue to next question
                </button>
              )}
            </div>
          )}
        </div>
      )}
    </Card>
  );
}
