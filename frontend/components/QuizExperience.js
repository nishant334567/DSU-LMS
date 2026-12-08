"use client";

import { useState } from "react";
import { startQuizSession, submitQuizAnswer } from "../lib/api";
import { Card, SectionHeader } from "./ui";

const MAXIMUM_QUESTIONS = 5;

function sessionStorageKey(studentId, courseId, topic) {
  return `lena:quiz-session:${encodeURIComponent(studentId)}:${encodeURIComponent(courseId)}:${encodeURIComponent(topic)}`;
}

export function QuizExperience({ studentId, courses }) {
  const [quiz, setQuiz] = useState(null);
  const [selectedOption, setSelectedOption] = useState(null);
  const [feedback, setFeedback] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [storageWarning, setStorageWarning] = useState("");

  async function startQuiz(course, topic) {
    setLoading(true);
    setError("");
    setStorageWarning("");
    try {
      const session = await startQuizSession({
        studentId,
        courseId: course._id,
        topic,
        maximumQuestions: MAXIMUM_QUESTIONS,
      });
      try {
        window.localStorage.setItem(
          sessionStorageKey(studentId, course._id, topic),
          session.session_id,
        );
      } catch {
        setStorageWarning("The quiz started, but this browser could not save its session ID.");
      }
      setQuiz({
        sessionId: session.session_id,
        courseId: course._id,
        courseName: course.name,
        topic,
        question: session.question,
        questionNumber: 1,
        correctAnswers: 0,
      });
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

  async function submitAnswer() {
    if (!quiz || selectedOption === null) return;
    setLoading(true);
    setError("");
    try {
      const result = await submitQuizAnswer(quiz.sessionId, {
        studentId,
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
        try {
          window.localStorage.removeItem(
            sessionStorageKey(studentId, quiz.courseId, quiz.topic),
          );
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
      {error && <div className="notice error-notice" role="alert">{error}</div>}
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
                <div className="quiz-topic-list">
                  {(course.topics || []).map((topic) => (
                    <button
                      className="quiz-topic-button"
                      disabled={loading}
                      key={topic}
                      onClick={() => startQuiz(course, topic)}
                      type="button"
                    >
                      {loading ? "Starting…" : `Start ${topic} quiz`}
                    </button>
                  ))}
                  {(!course.topics || course.topics.length === 0) && (
                    <p className="item-meta">No topics available.</p>
                  )}
                </div>
              </div>
            ))}
          </div>
        )
      ) : (
        <div className="quiz-session">
          <div className="quiz-session-meta">
            <span>{quiz.courseName} · {quiz.topic}</span>
            <span>Question {quiz.questionNumber} of {MAXIMUM_QUESTIONS}</span>
          </div>
          {!feedback ? (
            <>
              <h3 className="quiz-question">{quiz.question.question_text}</h3>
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
                    <span>{option}</span>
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
              <p className="quiz-explanation">{feedback.explanation}</p>
              {feedback.status === "completed" ? (
                <div className="quiz-completion">
                  <p>
                    Quiz complete — {feedback.correctAnswers} of {feedback.answeredCount} correct.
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
