"use client";

import Script from "next/script";
import { useCallback, useEffect, useRef, useState } from "react";
import { CoursePerformance, Overview, RecentActivity, TopicMastery, UpcomingAssessments, Welcome } from "../components/DashboardSections";
import { QuizExperience } from "../components/QuizExperience";
import { AiTutor } from "../components/AiTutor";
import { ClassMastery } from "../components/ClassMastery";
import { CourseDocuments } from "../components/CourseDocuments";
import { Card, LoadingState, SectionHeader } from "../components/ui";
import { completeProfile, createCourse, fetchCurrentUser, fetchDashboard, fetchFacultyCourses, fetchQuizProgress, googleSignIn, updateCourse } from "../lib/api";
import { DEPARTMENTS } from "../lib/departments";

const AUTH_TOKEN_KEY = "lena:auth-token";
const GOOGLE_CLIENT_ID = process.env.NEXT_PUBLIC_GOOGLE_CLIENT_ID || "";

export default function DashboardPage() {
  const [auth, setAuth] = useState(null);
  const [dashboard, setDashboard] = useState(null);
  const [quizProgress, setQuizProgress] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [gsiReady, setGsiReady] = useState(false);

  const [role, setRole] = useState("student");
  const [name, setName] = useState("");
  const [department, setDepartment] = useState(DEPARTMENTS[0]);
  const [program, setProgram] = useState("");
  const [semester, setSemester] = useState("1");
  const [designation, setDesignation] = useState("");
  const [facultyCourses, setFacultyCourses] = useState([]);
  const [documentsCourse, setDocumentsCourse] = useState(null);
  const [masteryCourse, setMasteryCourse] = useState(null);
  const [editingCourseId, setEditingCourseId] = useState(null);
  const [courseCode, setCourseCode] = useState("");
  const [courseName, setCourseName] = useState("");
  const [courseDept, setCourseDept] = useState(DEPARTMENTS[0]);
  const [courseSemester, setCourseSemester] = useState("1");
  const [courseCredits, setCourseCredits] = useState("3");
  const [courseTopics, setCourseTopics] = useState("");
  const [courseNotice, setCourseNotice] = useState("");

  const googleButtonRef = useRef(null);
  const request = useRef(null);

  const loadQuizProgress = useCallback(async (studentId, token, signal) => {
    try {
      const progress = await fetchQuizProgress(studentId, token, signal);
      if (!signal?.aborted) setQuizProgress(progress);
    } catch {
      if (!signal?.aborted) setQuizProgress([]);
    }
  }, []);

  const loadStudentDashboard = useCallback(async (studentId, token, signal) => {
    const [data] = await Promise.all([
      fetchDashboard(studentId, signal),
      loadQuizProgress(studentId, token, signal),
    ]);
    if (!signal?.aborted) setDashboard(data);
  }, [loadQuizProgress]);

  const loadFacultyState = useCallback(async (profile, signal) => {
    setCourseDept(profile.department || "");
    const courses = await fetchFacultyCourses(profile._id, signal);
    if (!signal?.aborted) setFacultyCourses(courses);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    request.current = controller;

    async function restoreSession() {
      let token = "";
      try {
        token = window.localStorage.getItem(AUTH_TOKEN_KEY) || "";
      } catch {
        token = "";
      }
      if (!token) {
        setLoading(false);
        return;
      }
      try {
        const session = await fetchCurrentUser(token, controller.signal);
        if (controller.signal.aborted) return;
        setAuth({ ...session, token });
        if (session.needs_profile) {
          setName(session.name || "");
        } else if (session.role === "student") {
          await loadStudentDashboard(session.profile._id, token, controller.signal);
        } else if (session.role === "faculty") {
          await loadFacultyState(session.profile, controller.signal);
        }
      } catch (err) {
        if (controller.signal.aborted) return;
        if (err.status === 401 || err.status === 404) {
          try { window.localStorage.removeItem(AUTH_TOKEN_KEY); } catch {}
          setAuth(null);
        } else {
          setError(err instanceof TypeError ? "Can't reach the service. Check that the backend is running." : err.message);
        }
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }

    restoreSession();
    return () => controller.abort();
  }, [loadStudentDashboard, loadFacultyState]);

  const handleGoogleCredential = useCallback(async (response) => {
    setLoading(true);
    setError("");
    try {
      const session = await googleSignIn(response.credential);
      try { window.localStorage.setItem(AUTH_TOKEN_KEY, session.token); } catch {}
      setAuth(session);
      if (session.needs_profile) {
        setName(session.name || "");
        setDashboard(null);
      } else if (session.role === "student") {
        await loadStudentDashboard(session.profile._id, session.token);
      } else if (session.role === "faculty") {
        await loadFacultyState(session.profile);
      }
    } catch (err) {
      setError(err instanceof TypeError ? "Can't reach the auth service. Check that the backend is running." : err.message);
    } finally {
      setLoading(false);
    }
  }, [loadStudentDashboard, loadFacultyState]);

  useEffect(() => {
    if (!gsiReady || auth || !GOOGLE_CLIENT_ID || !googleButtonRef.current) return;
    if (!window.google?.accounts?.id) return;

    window.google.accounts.id.initialize({
      client_id: GOOGLE_CLIENT_ID,
      callback: handleGoogleCredential,
    });
    googleButtonRef.current.innerHTML = "";
    window.google.accounts.id.renderButton(googleButtonRef.current, {
      theme: "outline",
      size: "large",
      shape: "pill",
      text: "signin_with",
    });
  }, [gsiReady, auth, handleGoogleCredential]);

  async function handleProfileSubmit(event) {
    event.preventDefault();
    if (!auth?.token) return;

    setLoading(true);
    setError("");
    try {
      const payload = role === "student"
        ? {
            role,
            name: name.trim(),
            department: department.trim(),
            program: program.trim(),
            semester: Number(semester),
          }
        : {
            role,
            name: name.trim(),
            department: department.trim(),
            designation: designation.trim(),
          };
      const session = await completeProfile(auth.token, payload);
      try { window.localStorage.setItem(AUTH_TOKEN_KEY, session.token); } catch {}
      setAuth(session);
      if (session.role === "student") {
        await loadStudentDashboard(session.profile._id, session.token);
      } else if (session.role === "faculty") {
        await loadFacultyState(session.profile);
      }
    } catch (err) {
      setError(err instanceof TypeError ? "Can't reach the service. Check that the backend is running." : err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleCourseSubmit(event) {
    event.preventDefault();
    if (!auth?.token) return;

    const topics = courseTopics.split(",").map((t) => t.trim()).filter(Boolean);
    if (topics.length === 0) {
      setError("Enter at least one topic (comma-separated).");
      return;
    }

    setLoading(true);
    setError("");
    setCourseNotice("");
    const payload = {
      code: courseCode.trim(),
      name: courseName.trim(),
      department: courseDept,
      semester: Number(courseSemester),
      credits: Number(courseCredits),
      topics,
    };
    try {
      if (editingCourseId) {
        const updated = await updateCourse(auth.token, editingCourseId, payload);
        setFacultyCourses((current) =>
          current.map((c) => (c._id === editingCourseId ? updated : c)),
        );
        setCourseNotice(`Updated ${updated.code} · ${updated.name}.`);
      } else {
        const created = await createCourse(auth.token, payload);
        setFacultyCourses((current) => [created, ...current]);
        setCourseNotice(`Added ${created.code} · ${created.name}.`);
        setDocumentsCourse(created);
      }
      resetCourseForm();
    } catch (err) {
      setError(err instanceof TypeError ? "Can't reach the service. Check that the backend is running." : err.message);
    } finally {
      setLoading(false);
    }
  }

  function startEditCourse(course) {
    setEditingCourseId(course._id);
    setCourseCode(course.code || "");
    setCourseName(course.name || "");
    setCourseDept(DEPARTMENTS.includes(course.department) ? course.department : DEPARTMENTS[0]);
    setCourseSemester(String(course.semester || 1));
    setCourseCredits(String(course.credits || 3));
    setCourseTopics((course.topics || []).join(", "));
    setCourseNotice("");
    setError("");
  }

  function resetCourseForm() {
    setEditingCourseId(null);
    setCourseCode("");
    setCourseName("");
    setCourseDept(DEPARTMENTS.includes(auth?.profile?.department) ? auth.profile.department : DEPARTMENTS[0]);
    setCourseSemester("1");
    setCourseCredits("3");
    setCourseTopics("");
  }

  function handleSignOut() {
    request.current?.abort();
    try { window.localStorage.removeItem(AUTH_TOKEN_KEY); } catch {}
    setAuth(null);
    setDashboard(null);
    setFacultyCourses([]);
    setDocumentsCourse(null);
    setCourseNotice("");
    setError("");
    window.google?.accounts?.id?.disableAutoSelect();
  }

  const headerLabel = auth?.role === "faculty" ? "FACULTY SPACE" : "STUDENT DASHBOARD";

  return (
    <div className="app-shell">
      <Script
        src="https://accounts.google.com/gsi/client"
        strategy="afterInteractive"
        onLoad={() => setGsiReady(true)}
      />

      <header className="site-header">
        <div className="header-inner">
          <a className="brand" href="/" aria-label="LENA home">
            <span className="brand-mark" aria-hidden="true">✳</span>
            <span>LENA<small>LEARNING ASSISTANT</small></span>
          </a>
          <span className="header-label"><span className="header-label-dot" /> {headerLabel}</span>
          <span className="header-school">DSU <span>·</span> {auth?.profile ? `${auth.profile.name} (${auth.profile._id})` : "Learning space"}</span>
        </div>
      </header>

      <main className="main-content">
        <div className="page-top">
          <div>
            <p className="breadcrumb">MY LEARNING <span>/</span> DASHBOARD</p>
            <p className="page-kicker">Your learning, all in one place.</p>
          </div>
          <div className="auth-actions">
            {!auth && (
              GOOGLE_CLIENT_ID ? (
                <div ref={googleButtonRef} />
              ) : (
                <span className="item-meta">Set <code>NEXT_PUBLIC_GOOGLE_CLIENT_ID</code> to enable Google Sign-In</span>
              )
            )}
            {auth && (
              <button className="quiz-secondary-button sign-out-button" onClick={handleSignOut} type="button">
                Sign out
              </button>
            )}
          </div>
        </div>

        {error && <div className="notice error-notice" role="alert">{error}</div>}
        {loading && <LoadingState />}

        {!auth && !loading && (
          <section className="welcome welcome-empty">
            <div>
              <p className="eyebrow welcome-eyebrow">WELCOME TO LENA</p>
              <h1>Your learning, <br />in focus<span className="welcome-dot">.</span></h1>
              <p>Sign in with your Google account to open your student dashboard or set up your faculty profile.</p>
              <span className="welcome-tag">A little progress, every day <span aria-hidden="true">✳</span></span>
            </div>
            <div className="welcome-art" aria-hidden="true"><div className="art-orbit orbit-one" /><div className="art-orbit orbit-two" /><div className="art-center">✳</div></div>
          </section>
        )}

        {auth?.needs_profile && !loading && (
          <Card className="profile-card">
            <SectionHeader
              eyebrow="FIRST-TIME SETUP"
              title="Complete your profile"
              description={`Signed in as ${auth.email}. Tell us your role to finish setting up your account.`}
            />
            <form className="profile-form" onSubmit={handleProfileSubmit}>
              <div className="role-toggle" role="group" aria-label="Select role">
                <button
                  className={`role-pill${role === "student" ? " is-active" : ""}`}
                  onClick={() => setRole("student")}
                  type="button"
                >
                  Student
                </button>
                <button
                  className={`role-pill${role === "faculty" ? " is-active" : ""}`}
                  onClick={() => setRole("faculty")}
                  type="button"
                >
                  Faculty
                </button>
              </div>

              <div className="profile-fields">
                <label>
                  Full name
                  <input value={name} onChange={(e) => setName(e.target.value)} required />
                </label>
                <label>
                  Department
                  <select value={department} onChange={(e) => setDepartment(e.target.value)} required>
                    {DEPARTMENTS.map((dept) => (
                      <option key={dept} value={dept}>{dept}</option>
                    ))}
                  </select>
                </label>
                {role === "student" ? (
                  <>
                    <label>
                      Program
                      <input value={program} onChange={(e) => setProgram(e.target.value)} placeholder="e.g. B.Tech" required />
                    </label>
                    <label>
                      Semester
                      <input type="number" min="1" value={semester} onChange={(e) => setSemester(e.target.value)} required />
                    </label>
                  </>
                ) : (
                  <label>
                    Designation
                    <input value={designation} onChange={(e) => setDesignation(e.target.value)} placeholder="e.g. Assistant Professor" required />
                  </label>
                )}
              </div>

              <button className="quiz-primary-button" disabled={loading} type="submit">
                {loading ? "Saving…" : "Save profile"}
              </button>
            </form>
          </Card>
        )}

        {auth && !auth.needs_profile && auth.role === "faculty" && !loading && (
          documentsCourse ? (
            <CourseDocuments key={documentsCourse._id} course={documentsCourse} token={auth.token} onBack={() => setDocumentsCourse(null)} />
          ) : masteryCourse ? (
            <ClassMastery key={masteryCourse._id} course={masteryCourse} token={auth.token} onBack={() => setMasteryCourse(null)} />
          ) : (
          <>
            <section className="welcome">
              <div>
                <p className="eyebrow welcome-eyebrow">FACULTY PROFILE</p>
                <h1>Welcome, {auth.profile.name}<span className="welcome-dot">.</span></h1>
                <div className="profile-details">
                  <span>{auth.profile._id}</span>
                  <span className="profile-divider" />
                  <span>{auth.profile.department}</span>
                  <span className="profile-divider" />
                  <span>{auth.profile.designation}</span>
                </div>
                <span className="welcome-tag">Courses you add appear for students in that department</span>
              </div>
              <div className="welcome-art" aria-hidden="true"><div className="art-orbit orbit-one" /><div className="art-orbit orbit-two" /><div className="art-center">✳</div></div>
            </section>

            <div className="dashboard-grid">
              <Card>
                <SectionHeader
                  eyebrow={editingCourseId ? "EDIT COURSE" : "LAUNCH COURSE"}
                  title={editingCourseId ? "Edit course" : "Add a new course"}
                  description="Students in the matching department will see it immediately."
                />
                {courseNotice && <div className="notice" role="status">{courseNotice}</div>}
                <form className="profile-form" onSubmit={handleCourseSubmit}>
                  <div className="profile-fields">
                    <label>
                      Course code
                      <input value={courseCode} onChange={(e) => setCourseCode(e.target.value)} placeholder="e.g. CSE301" required />
                    </label>
                    <label>
                      Course name
                      <input value={courseName} onChange={(e) => setCourseName(e.target.value)} placeholder="e.g. Machine Learning" required />
                    </label>
                    <label>
                      Department
                      <select value={courseDept} onChange={(e) => setCourseDept(e.target.value)} required>
                        {DEPARTMENTS.map((dept) => (
                          <option key={dept} value={dept}>{dept}</option>
                        ))}
                      </select>
                    </label>
                    <label>
                      Semester
                      <input type="number" min="1" value={courseSemester} onChange={(e) => setCourseSemester(e.target.value)} required />
                    </label>
                    <label>
                      Credits
                      <input type="number" min="1" value={courseCredits} onChange={(e) => setCourseCredits(e.target.value)} required />
                    </label>
                    <label>
                      Topics (comma-separated)
                      <input value={courseTopics} onChange={(e) => setCourseTopics(e.target.value)} placeholder="e.g. Linear Regression, Decision Trees" required />
                    </label>
                  </div>
                  <div className="auth-actions">
                    <button className="quiz-primary-button" disabled={loading} type="submit">
                      {loading ? "Saving…" : editingCourseId ? "Save changes" : "Add course"}
                    </button>
                    {editingCourseId && (
                      <button className="quiz-secondary-button sign-out-button" onClick={resetCourseForm} type="button">
                        Cancel
                      </button>
                    )}
                  </div>
                </form>
              </Card>

              <Card>
                <SectionHeader
                  eyebrow="YOUR COURSES"
                  title="Launched courses"
                  description="Courses you created for students."
                />
                {facultyCourses.length === 0 ? (
                  <p className="empty-state">No courses launched yet.</p>
                ) : (
                  <div className="quiz-course-list">
                    {facultyCourses.map((course) => (
                      <div className="quiz-course" key={course._id}>
                        <div className="course-item-row">
                          <div>
                            <p className="quiz-course-title">{course.code} · {course.name}</p>
                            <p className="item-meta">{course.department} · Sem {course.semester} · {course.credits} credits</p>
                          </div>
                          <div className="auth-actions">
                            <button className="course-edit-button" onClick={() => setMasteryCourse(course)} type="button">Class mastery</button>
                            <button className="course-edit-button" onClick={() => setDocumentsCourse(course)} type="button">Documents</button>
                            <button className="course-edit-button" onClick={() => startEditCourse(course)} type="button">Edit</button>
                          </div>
                        </div>
                        <p className="item-meta">{(course.topics || []).join(", ")}</p>
                      </div>
                    ))}
                  </div>
                )}
              </Card>
            </div>
          </>
          )
        )}

        {auth && !auth.needs_profile && auth.role === "student" && dashboard && (
          <>
            <Welcome student={dashboard.student} />
            <Overview attendance={dashboard.overall_attendance_percentage} courses={dashboard.enrolled_courses} performance={dashboard.course_performance} />
            <QuizExperience
              studentId={dashboard.student._id}
              token={auth.token}
              courses={dashboard.enrolled_courses}
              onComplete={() => loadQuizProgress(dashboard.student._id, auth.token)}
            />
            <AiTutor studentId={dashboard.student._id} token={auth.token} courses={dashboard.enrolled_courses} />
            <div className="dashboard-grid">
              <div className="dashboard-column"><CoursePerformance courses={dashboard.course_performance} /><RecentActivity events={dashboard.recent_learning_activity} /></div>
              <div className="dashboard-column"><UpcomingAssessments assessments={dashboard.upcoming_assessments} /><TopicMastery progress={quizProgress} /></div>
            </div>
          </>
        )}
      </main>
      <footer className="footer"><span>LENA <span className="footer-dot">✳</span> Learning Experience &amp; Nurturing Agent</span><span>Made for curious minds.</span></footer>
    </div>
  );
}
