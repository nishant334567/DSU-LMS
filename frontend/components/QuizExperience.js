"use client";

// Topic quizzes for students: choosing a topic, then answering questions.

import { useEffect, useState } from "react";
import { resumeQuizSession, startQuizSession, submitQuizAnswer } from "../lib/api";
import { QuizFeedback, QuizQuestion } from "./QuizSession";
import { TopicPicker } from "./TopicPicker";
import { Card, EmptyState, ErrorNotice, SectionHeader } from "./ui";

const MAXIMUM_QUESTIONS = 5;

/** Return the browser storage key for a topic's unfinished session. */
function sessionStorageKey(studentId, courseId, topic) {
  return `lena:quiz-session:${[studentId, courseId, topic].map(encodeURIComponent).join(":")}`;
}

/** The practice card, showing either the course list or the quiz in progress. */
export function QuizExperience({ studentId, token, courses, progress, onComplete }) {
  const [quiz, setQuiz] = useState(null);
  const [feedback, setFeedback] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [storageWarning, setStorageWarning] = useState("");
  const [savedSessions, setSavedSessions] = useState({});
  const [pickerCourse, setPickerCourse] = useState(null);

  useEffect(() => {
    const keys = courses.flatMap((course) => (course.topics || []).map((topic) => sessionStorageKey(studentId, course._id, topic)));
    try {
      setSavedSessions(Object.fromEntries(keys.map((key) => [key, window.localStorage.getItem(key)])));
    } catch {
      setStorageWarning("This browser could not read saved quiz sessions.");
    }
  }, [studentId, courses]);

  /** Return the picker course's saved session ID for a topic, if any. */
  function savedSessionId(topic) {
    return savedSessions[sessionStorageKey(studentId, pickerCourse._id, topic)];
  }

  /** Update whether a topic shows Resume or Start. */
  function setSavedSession(key, sessionId) {
    setSavedSessions((current) => ({ ...current, [key]: sessionId }));
  }

  /** Resume the topic's saved quiz, or start and save a new one. */
  async function openQuiz(topic) {
    const course = pickerCourse;
    const storageKey = sessionStorageKey(studentId, course._id, topic);
    const savedId = savedSessionId(topic);
    setLoading(true);
    setError("");
    setStorageWarning("");
    try {
      const session = savedId
        ? await resumeQuizSession(savedId, studentId, token)
        : await startQuizSession({ studentId, token, courseId: course._id, topic, maximumQuestions: MAXIMUM_QUESTIONS });
      if (!savedId) {
        try {
          window.localStorage.setItem(storageKey, session.session_id);
          setSavedSession(storageKey, session.session_id);
        } catch {
          setStorageWarning("The quiz started, but this browser could not save its session ID.");
        }
      }
      setQuiz({
        sessionId: session.session_id,
        storageKey,
        courseName: course.name,
        topic,
        question: session.question,
        questionNumber: session.question_number,
        maximumQuestions: session.maximum_questions,
        correctAnswers: session.correct_answers,
      });
      setPickerCourse(null);
      setFeedback(null);
    } catch (requestError) {
      const cannotResume = savedId && requestError.status;
      if (cannotResume) setSavedSession(storageKey, null);
      setError(requestError.message);
    } finally {
      setLoading(false);
    }
  }

  /** Submit the chosen option and show its feedback; forget the session once the quiz is over. */
  async function submitAnswer(selectedOption) {
    setLoading(true);
    setError("");
    try {
      const result = await submitQuizAnswer(quiz.sessionId, {
        studentId, token, questionId: quiz.question.question_id, selectedOption,
      });
      setFeedback({
        ...result,
        answeredCount: quiz.questionNumber,
        correctAnswers: quiz.correctAnswers + Number(result.is_correct),
      });
      if (result.status === "completed") {
        onComplete();
        try {
          window.localStorage.removeItem(quiz.storageKey);
          setSavedSession(quiz.storageKey, null);
        } catch {
          setStorageWarning("Quiz completed, but its saved session ID could not be removed.");
        }
      }
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setLoading(false);
    }
  }

  /** Move on to the question that came with the feedback. */
  function showNextQuestion() {
    setQuiz((current) => ({
      ...current,
      question: feedback.next_question,
      questionNumber: current.questionNumber + 1,
      correctAnswers: feedback.correctAnswers,
    }));
    setFeedback(null);
  }

  /** Open or close the topic picker. */
  function showPicker(course) {
    setError("");
    setPickerCourse(course);
  }

  /** Go back to the course list. */
  function exitQuiz() {
    setQuiz(null);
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
      {!pickerCourse && <ErrorNotice>{error}</ErrorNotice>}
      {storageWarning && <div className="notice" role="status">{storageWarning}</div>}

      {quiz ? (
        <div className="quiz-session">
          <div className="quiz-session-meta">
            <span>{quiz.courseName} · {quiz.topic}</span>
            <span>Question {quiz.questionNumber} of {quiz.maximumQuestions}</span>
          </div>
          {feedback
            ? <QuizFeedback feedback={feedback} onNext={showNextQuestion} onExit={exitQuiz} />
            : <QuizQuestion key={quiz.question.question_id} question={quiz.question} loading={loading} onSubmit={submitAnswer} onExit={exitQuiz} />}
        </div>
      ) : (
        <CourseList courses={courses} onPick={showPicker} />
      )}
      {pickerCourse && (
        <TopicPicker
          course={pickerCourse}
          error={error}
          isSaved={(topic) => Boolean(savedSessionId(topic))}
          loading={loading}
          onClose={() => showPicker(null)}
          onPick={openQuiz}
          progress={progress}
        />
      )}
    </Card>
  );
}

/** The student's courses, each with a button to pick a quiz topic. */
function CourseList({ courses, onPick }) {
  if (courses.length === 0) return <EmptyState>No enrolled courses are available for quiz practice.</EmptyState>;
  return (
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
              onClick={() => onPick(course)}
              type="button"
            >
              Take quiz
            </button>
          ) : (
            <p className="item-meta">No topics available.</p>
          )}
        </div>
      ))}
    </div>
  );
}
