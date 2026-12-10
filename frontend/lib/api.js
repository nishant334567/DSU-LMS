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

async function postJson(url, body, fallbackMessage) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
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

export function startQuizSession({ studentId, courseId, topic, maximumQuestions }) {
  return postJson(
    "/api/v1/quiz/sessions",
    {
      student_id: studentId,
      course_id: courseId,
      topic,
      maximum_questions: maximumQuestions,
    },
    "Could not start a quiz. Please try again.",
  );
}

export async function resumeQuizSession(sessionId, studentId) {
  const fallbackMessage = "Could not resume this quiz. Please try again.";
  const response = await fetch(
    `/api/v1/quiz/sessions/${encodeURIComponent(sessionId)}?student_id=${encodeURIComponent(studentId)}`,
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

export function submitQuizAnswer(sessionId, { studentId, questionId, selectedOption }) {
  return postJson(
    `/api/v1/quiz/sessions/${encodeURIComponent(sessionId)}/answers`,
    {
      student_id: studentId,
      question_id: questionId,
      selected_option: selectedOption,
    },
    "Could not submit your answer. Please try again.",
  );
}
