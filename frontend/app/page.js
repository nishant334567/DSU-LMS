"use client";

// The app's single page: sign-in, profile setup, and the student and faculty views.

import { useCallback, useEffect, useRef, useState } from "react";
import { AiTutor } from "../components/AiTutor";
import { AppShell } from "../components/AppShell";
import { ClassMastery } from "../components/ClassMastery";
import { CourseDocuments } from "../components/CourseDocuments";
import { FacultyCourses } from "../components/FacultyCourses";
import { GoogleSignIn } from "../components/GoogleSignIn";
import { ProfileForm } from "../components/ProfileForm";
import { StudentDashboard } from "../components/StudentDashboard";
import { Banner, EmptyState, ErrorNotice, LoadingState } from "../components/ui";
import { completeProfile, fetchCurrentUser, fetchDashboard, fetchFacultyCourses, fetchQuizProgress, googleSignIn } from "../lib/api";
import { clearToken, readToken, saveToken } from "../lib/session";

const COURSE_VIEWS = { mastery: ClassMastery, documents: CourseDocuments };
const STUDENT_NAVIGATION = [{
  title: "Dashboard",
  items: [
    { label: "Overview", href: "#overview" },
    { label: "Practice quiz", href: "#practice-quiz" },
    { label: "Course performance", href: "#course-performance" },
    { label: "Recent activity", href: "#recent-activity" },
    { label: "Assessments", href: "#assessments" },
    { label: "Topic mastery", href: "#topic-mastery" },
  ],
}];

/** Restore the saved session; null if there is none or it is no longer valid. */
async function restoreSession(signal) {
  const token = readToken();
  if (!token) return null;
  try {
    return { ...(await fetchCurrentUser(token, signal)), token };
  } catch (error) {
    if (error.status !== 401 && error.status !== 404) throw error;
    clearToken();
    return null;
  }
}

/** The whole app, inside the shared three-panel layout. */
export default function DashboardPage() {
  const [auth, setAuth] = useState(null);
  const [dashboard, setDashboard] = useState(null);
  const [quizProgress, setQuizProgress] = useState([]);
  const [facultyCourses, setFacultyCourses] = useState([]);
  const [courseView, setCourseView] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const restoring = useRef(null);

  const isStudent = auth?.role === "student" && dashboard;
  const isFaculty = auth?.role === "faculty";
  const CourseView = COURSE_VIEWS[courseView?.type];

  /** Load the student's topic mastery; without it the dashboard still works. */
  const loadQuizProgress = useCallback(async (studentId, token, signal) => {
    const progress = await fetchQuizProgress(studentId, token, signal).catch(() => []);
    if (!signal?.aborted) setQuizProgress(progress);
  }, []);

  /** Sign in with the session a request returns, and load what its role needs. */
  const openSession = useCallback(async (requestSession, signal) => {
    setLoading(true);
    setError("");
    try {
      const session = await requestSession();
      if (!session || signal?.aborted) return;
      saveToken(session.token);
      setAuth(session);
      if (session.role === "student") {
        const [data] = await Promise.all([
          fetchDashboard(session.profile._id, signal),
          loadQuizProgress(session.profile._id, session.token, signal),
        ]);
        if (!signal?.aborted) setDashboard(data);
      } else if (session.role === "faculty") {
        const courses = await fetchFacultyCourses(session.profile._id, signal);
        if (!signal?.aborted) setFacultyCourses(courses);
      }
    } catch (err) {
      if (!signal?.aborted) setError(err.message);
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [loadQuizProgress]);

  /** Sign in with a Google ID token. */
  const signIn = useCallback((idToken) => openSession(() => googleSignIn(idToken)), [openSession]);

  useEffect(() => {
    const controller = new AbortController();
    restoring.current = controller;
    openSession(() => restoreSession(controller.signal), controller.signal);
    return () => controller.abort();
  }, [openSession]);

  /** Show a saved course in the list, and open the documents page of a new one. */
  function handleCourseSaved(course, isNew) {
    setFacultyCourses((current) => (isNew ? [course, ...current] : current.map((old) => (old._id === course._id ? course : old))));
    if (isNew) setCourseView({ type: "documents", course });
  }

  /** Return the left panel's links for the signed-in role. */
  function navigation() {
    if (isStudent) return STUDENT_NAVIGATION;
    if (!isFaculty) return [{ title: "Welcome", items: [{ label: "Home", href: "/" }] }];
    /** Return a link to one of a course's pages. */
    const courseLink = (label, type, course) => ({
      label,
      active: courseView?.type === type && courseView.course._id === course._id,
      onSelect: () => setCourseView({ type, course }),
    });
    return [
      { title: "Faculty", items: [{ label: "All courses", active: !courseView, onSelect: () => setCourseView(null) }] },
      ...facultyCourses.map((course) => ({
        title: course.code,
        items: [courseLink("Class mastery", "mastery", course), courseLink("Documents", "documents", course)],
      })),
    ];
  }

  /** Forget the session and everything loaded for it. */
  function handleSignOut() {
    restoring.current?.abort();
    clearToken();
    setAuth(null);
    setDashboard(null);
    setFacultyCourses([]);
    setCourseView(null);
    setLoading(false);
    setError("");
    window.google?.accounts?.id?.disableAutoSelect();
  }

  return (
    <AppShell
      account={auth?.profile ? `${auth.profile.name} (${auth.profile._id})` : "Learning space"}
      label={isFaculty ? "FACULTY SPACE" : "STUDENT DASHBOARD"}
      navigation={navigation()}
      tutor={isStudent
        ? <AiTutor key={dashboard.student._id} studentId={dashboard.student._id} token={auth.token} />
        : <EmptyState>{isFaculty ? "The AI tutor is available to students." : "Sign in as a student to chat with the AI tutor."}</EmptyState>}
    >
      <div className="page-top">
        <div>
          <p className="breadcrumb">MY LEARNING <span>/</span> DASHBOARD</p>
          <p className="page-kicker">Your learning, all in one place.</p>
        </div>
        <div className="auth-actions">
          {auth
            ? <button className="quiz-secondary-button sign-out-button" onClick={handleSignOut} type="button">Sign out</button>
            : <GoogleSignIn onCredential={signIn} />}
        </div>
      </div>

      <ErrorNotice>{error}</ErrorNotice>
      {loading && <LoadingState />}

      {!auth && !loading && (
        <Banner eyebrow="WELCOME TO LENA" title={<>Your learning, <br />in focus</>}>
          <p>Sign in with your Google account to open your student dashboard or set up your faculty profile.</p>
          <span className="welcome-tag">A little progress, every day <span aria-hidden="true">✳</span></span>
        </Banner>
      )}

      {auth?.needs_profile && (
        <ProfileForm
          email={auth.email}
          defaultName={auth.name || ""}
          loading={loading}
          onSave={(profile) => openSession(() => completeProfile(auth.token, profile))}
        />
      )}

      {isFaculty && !loading && (
        <>
          {CourseView && (
            <CourseView key={courseView.course._id} course={courseView.course} token={auth.token} onBack={() => setCourseView(null)} />
          )}
          <div hidden={Boolean(courseView)}>
            <FacultyCourses
              profile={auth.profile}
              token={auth.token}
              courses={facultyCourses}
              onSaved={handleCourseSaved}
              onOpen={(type, course) => setCourseView({ type, course })}
            />
          </div>
        </>
      )}

      {isStudent && (
        <StudentDashboard
          dashboard={dashboard}
          token={auth.token}
          quizProgress={quizProgress}
          onQuizComplete={() => loadQuizProgress(dashboard.student._id, auth.token)}
        />
      )}
    </AppShell>
  );
}
