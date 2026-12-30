// Calls to the LMS backend, one function per endpoint.

const AUTH = "/api/v1/auth";
const COURSES = "/api/v1/courses";
const QUIZ_SESSIONS = "/api/v1/quiz/sessions";

/** Send a request and return its JSON; errors carry a readable message and the HTTP status, if any. */
async function request(url, fallbackMessage, { method = "GET", token, json, body, signal } = {}) {
  const headers = {
    ...(token && { Authorization: `Bearer ${token}` }),
    ...(json && { "Content-Type": "application/json" }),
  };
  let response;
  try {
    response = await fetch(url, { method, headers, body: json ? JSON.stringify(json) : body, signal });
  } catch (error) {
    if (error instanceof TypeError) throw new Error("Can't reach the service. Check that the backend is running.");
    throw error;
  }
  const data = await response.json().catch(() => null);
  if (!response.ok || data === null) {
    const message = typeof data?.detail === "string" ? data.detail : fallbackMessage;
    throw Object.assign(new Error(message), { status: response.status });
  }
  return data;
}

/** Return the URL of a course. */
function courseUrl(courseId) {
  return `${COURSES}/${encodeURIComponent(courseId)}`;
}

/** Return the URL of a course document. */
function documentUrl(courseId, documentId) {
  return `${courseUrl(courseId)}/documents/${encodeURIComponent(documentId)}`;
}

/** Return a multipart form body with the given fields. */
function formData(fields) {
  const body = new FormData();
  Object.entries(fields).forEach(([name, value]) => body.append(name, value));
  return body;
}

/** Exchange a Google ID token for an app session. */
export function googleSignIn(idToken) {
  return request(`${AUTH}/google`, "Could not sign in with Google. Please try again.", {
    method: "POST", json: { id_token: idToken },
  });
}

/** Create the signed-in user's profile and return their session. */
export function completeProfile(token, profile) {
  return request(`${AUTH}/profile`, "Could not save your profile. Please try again.", { method: "POST", token, json: profile });
}

/** Return the user a session token belongs to. */
export function fetchCurrentUser(token, signal) {
  return request(`${AUTH}/me`, "Session expired. Please sign in again.", { token, signal });
}

/** Return the courses a faculty member owns. */
export function fetchFacultyCourses(facultyId, signal) {
  return request(`${COURSES}?faculty_id=${encodeURIComponent(facultyId)}`, "Could not load courses. Please try again.", { signal });
}

/** Create a course. */
export function createCourse(token, course) {
  return request(COURSES, "Could not create the course. Please try again.", { method: "POST", token, json: course });
}

/** Update a course. */
export function updateCourse(token, courseId, course) {
  return request(courseUrl(courseId), "Could not update the course. Please try again.", { method: "PUT", token, json: course });
}

/** Return a course's student mastery per topic. */
export function fetchMasteryHeatmap(token, courseId, signal) {
  return request(`${courseUrl(courseId)}/mastery-heatmap`, "Could not load class mastery.", { token, signal });
}

/** Return a course's uploaded documents. */
export function fetchCourseDocuments(token, courseId, signal) {
  return request(`${courseUrl(courseId)}/documents`, "Could not load course documents.", { token, signal });
}

/** Upload a PDF for a whole course or one topic. */
export function uploadCourseDocument(token, courseId, scope, topic, file) {
  return request(`${courseUrl(courseId)}/documents`, "Could not upload the document.", {
    method: "POST", token, body: formData({ scope, ...(scope === "topic" && { topic_id: topic }), file }),
  });
}

/** Replace a document with a new PDF. */
export function replaceCourseDocument(token, courseId, documentId, file) {
  return request(`${documentUrl(courseId, documentId)}/replace`, "Could not replace the document.", {
    method: "POST", token, body: formData({ file }),
  });
}

/** Delete a document and its questions. */
export function deleteCourseDocument(token, courseId, documentId) {
  return request(documentUrl(courseId, documentId), "Could not delete the document.", { method: "DELETE", token });
}

/** Refresh and return a document's processing status. */
export function fetchDocumentStatus(token, courseId, documentId, signal) {
  return request(`${documentUrl(courseId, documentId)}/status`, "Could not check document status.", { token, signal });
}

/** Return the questions generated from a document. */
export function fetchDocumentQuestions(token, courseId, documentId, signal) {
  return request(`${documentUrl(courseId, documentId)}/questions`, "Could not load the questions.", { token, signal });
}

/** Approve a document's pending questions and return all its questions. */
export function approveAllQuestions(token, courseId, documentId) {
  return request(`${documentUrl(courseId, documentId)}/questions/approve-all`, "Could not approve the questions.", { method: "POST", token });
}

/** Edit, approve or reject a question and return it. */
export function updateQuestion(token, courseId, questionId, changes) {
  return request(`${courseUrl(courseId)}/questions/${encodeURIComponent(questionId)}`, "Could not save the question.", {
    method: "PATCH", token, json: changes,
  });
}

/** Return everything on a student's dashboard. */
export function fetchDashboard(studentId, signal) {
  return request(`/api/v1/students/${encodeURIComponent(studentId)}/dashboard`, "Could not load your dashboard. Please try again.", { signal });
}

/** Return a student's mastery and latest quiz result per topic. */
export function fetchQuizProgress(studentId, token, signal) {
  return request(`/api/v1/students/${encodeURIComponent(studentId)}/quiz-progress`, "Could not load your quiz progress.", { token, signal });
}

/** Start a quiz on a topic. */
export function startQuizSession({ studentId, courseId, topic, maximumQuestions, token }) {
  return request(QUIZ_SESSIONS, "Could not start a quiz. Please try again.", {
    method: "POST", token, json: { student_id: studentId, course_id: courseId, topic, maximum_questions: maximumQuestions },
  });
}

/** Return an unfinished quiz at its current question. */
export function resumeQuizSession(sessionId, studentId, token) {
  return request(
    `${QUIZ_SESSIONS}/${encodeURIComponent(sessionId)}?student_id=${encodeURIComponent(studentId)}`,
    "Could not resume this quiz. Please try again.",
    { token },
  );
}

/** Submit an answer and return its feedback. */
export function submitQuizAnswer(sessionId, { studentId, questionId, selectedOption, token }) {
  return request(`${QUIZ_SESSIONS}/${encodeURIComponent(sessionId)}/answers`, "Could not submit your answer. Please try again.", {
    method: "POST", token, json: { student_id: studentId, question_id: questionId, selected_option: selectedOption },
  });
}

/** Ask the AI tutor a question. */
export function askTutor({ studentId, token, question, history }) {
  return request("/api/v1/tutor/ask", "The tutor could not answer. Please try again.", {
    method: "POST", token, json: { student_id: studentId, question, history },
  });
}
