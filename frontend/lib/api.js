export function googleSignIn(idToken) {
  return postJson(
    "/api/v1/auth/google",
    { id_token: idToken },
    "Could not sign in with Google. Please try again.",
  );
}

export async function completeProfile(token, profile) {
  const fallbackMessage = "Could not save your profile. Please try again.";
  const response = await fetch("/api/v1/auth/profile", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify(profile),
  });
  let data;
  try {
    data = await response.json();
  } catch {
    throw new Error(fallbackMessage);
  }
  if (!response.ok) {
    throw new Error(typeof data.detail === "string" ? data.detail : fallbackMessage);
  }
  return data;
}

export async function fetchCurrentUser(token, signal) {
  const response = await fetch("/api/v1/auth/me", {
    headers: { Authorization: `Bearer ${token}` },
    signal,
  });
  if (!response.ok) {
    const error = new Error("Session expired. Please sign in again.");
    error.status = response.status;
    throw error;
  }
  return response.json();
}

export async function fetchFacultyCourses(facultyId, signal) {
  const response = await fetch(
    `/api/v1/courses?faculty_id=${encodeURIComponent(facultyId)}`,
    { signal },
  );
  if (!response.ok) {
    throw new Error("Could not load courses. Please try again.");
  }
  return response.json();
}

export async function createCourse(token, course) {
  const fallbackMessage = "Could not create the course. Please try again.";
  const response = await fetch("/api/v1/courses", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify(course),
  });
  let data;
  try {
    data = await response.json();
  } catch {
    throw new Error(fallbackMessage);
  }
  if (!response.ok) {
    throw new Error(typeof data.detail === "string" ? data.detail : fallbackMessage);
  }
  return data;
}

export async function updateCourse(token, courseId, course) {
  const fallbackMessage = "Could not update the course. Please try again.";
  const response = await fetch(`/api/v1/courses/${encodeURIComponent(courseId)}`, {
    method: "PUT",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify(course),
  });
  let data;
  try {
    data = await response.json();
  } catch {
    throw new Error(fallbackMessage);
  }
  if (!response.ok) {
    throw new Error(typeof data.detail === "string" ? data.detail : fallbackMessage);
  }
  return data;
}

async function requestJson(url, options, fallbackMessage) {
  const response = await fetch(url, options);
  let data;
  try {
    data = await response.json();
  } catch {
    throw new Error(fallbackMessage);
  }
  if (!response.ok) {
    throw new Error(typeof data.detail === "string" ? data.detail : fallbackMessage);
  }
  return data;
}

export function fetchCourseDocuments(token, courseId, signal) {
  return requestJson(
    `/api/v1/courses/${encodeURIComponent(courseId)}/documents`,
    { headers: { Authorization: `Bearer ${token}` }, signal },
    "Could not load course documents.",
  );
}

export function uploadCourseDocument(token, courseId, scope, topic, file) {
  const body = new FormData();
  body.append("scope", scope);
  if (scope === "topic") body.append("topic_id", topic);
  body.append("file", file);
  return requestJson(
    `/api/v1/courses/${encodeURIComponent(courseId)}/documents`,
    { method: "POST", headers: { Authorization: `Bearer ${token}` }, body },
    "Could not upload the document.",
  );
}

function documentUrl(courseId, documentId) {
  return `/api/v1/courses/${encodeURIComponent(courseId)}/documents/${encodeURIComponent(documentId)}`;
}

export function replaceCourseDocument(token, courseId, documentId, file) {
  const body = new FormData();
  body.append("file", file);
  return requestJson(
    `${documentUrl(courseId, documentId)}/replace`,
    { method: "POST", headers: { Authorization: `Bearer ${token}` }, body },
    "Could not replace the document.",
  );
}

export function deleteCourseDocument(token, courseId, documentId) {
  return requestJson(
    documentUrl(courseId, documentId),
    { method: "DELETE", headers: { Authorization: `Bearer ${token}` } },
    "Could not delete the document.",
  );
}

export function fetchDocumentQuestions(token, courseId, documentId, signal) {
  return requestJson(
    `${documentUrl(courseId, documentId)}/questions`,
    { headers: { Authorization: `Bearer ${token}` }, signal },
    "Could not load the questions.",
  );
}

export function approveAllQuestions(token, courseId, documentId) {
  return requestJson(
    `${documentUrl(courseId, documentId)}/questions/approve-all`,
    { method: "POST", headers: { Authorization: `Bearer ${token}` } },
    "Could not approve the questions.",
  );
}

export function updateQuestion(token, courseId, questionId, changes) {
  return requestJson(
    `/api/v1/courses/${encodeURIComponent(courseId)}/questions/${encodeURIComponent(questionId)}`,
    {
      method: "PATCH",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
      body: JSON.stringify(changes),
    },
    "Could not save the question.",
  );
}

export function fetchDocumentStatus(token, courseId, documentId, signal) {
  return requestJson(
    `${documentUrl(courseId, documentId)}/status`,
    { headers: { Authorization: `Bearer ${token}` }, signal },
    "Could not check document status.",
  );
}

export async function fetchDashboard(studentId, signal) {
  const response = await fetch(
    `/api/v1/students/${encodeURIComponent(studentId)}/dashboard`,
    { signal },
  );

  if (!response.ok) {
    if (response.status === 404) {
      throw new Error("Student not found. Check the ID and try again.");
    }
    throw new Error("Could not load your dashboard. Please try again.");
  }

  return response.json();
}

async function postJson(url, body, fallbackMessage, token) {
  const response = await fetch(url, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(body),
  });
  let data;
  try {
    data = await response.json();
  } catch {
    throw new Error(fallbackMessage);
  }
  if (!response.ok) {
    throw new Error(typeof data.detail === "string" ? data.detail : fallbackMessage);
  }
  return data;
}

export function startQuizSession({ studentId, courseId, topic, maximumQuestions, token }) {
  return postJson(
    "/api/v1/quiz/sessions",
    {
      student_id: studentId,
      course_id: courseId,
      topic,
      maximum_questions: maximumQuestions,
    },
    "Could not start a quiz. Please try again.",
    token,
  );
}

export async function resumeQuizSession(sessionId, studentId, token) {
  const fallbackMessage = "Could not resume this quiz. Please try again.";
  const response = await fetch(
    `/api/v1/quiz/sessions/${encodeURIComponent(sessionId)}?student_id=${encodeURIComponent(studentId)}`,
    { headers: { Authorization: `Bearer ${token}` } },
  );
  let data;
  try {
    data = await response.json();
  } catch {
    throw new Error(fallbackMessage);
  }
  if (!response.ok) {
    throw new Error(typeof data.detail === "string" ? data.detail : fallbackMessage);
  }
  return data;
}

export function submitQuizAnswer(sessionId, { studentId, questionId, selectedOption, token }) {
  return postJson(
    `/api/v1/quiz/sessions/${encodeURIComponent(sessionId)}/answers`,
    {
      student_id: studentId,
      question_id: questionId,
      selected_option: selectedOption,
    },
    "Could not submit your answer. Please try again.",
    token,
  );
}

export function fetchQuizProgress(studentId, token, signal) {
  return requestJson(
    `/api/v1/students/${encodeURIComponent(studentId)}/quiz-progress`,
    { headers: { Authorization: `Bearer ${token}` }, signal },
    "Could not load your quiz progress.",
  );
}

export function fetchMasteryHeatmap(token, courseId, signal) {
  return requestJson(
    `/api/v1/courses/${encodeURIComponent(courseId)}/mastery-heatmap`,
    { headers: { Authorization: `Bearer ${token}` }, signal },
    "Could not load class mastery.",
  );
}

export function askTutor({ studentId, token, question, history }) {
  return postJson(
    "/api/v1/tutor/ask",
    { student_id: studentId, question, history },
    "The tutor could not answer. Please try again.",
    token,
  );
}
