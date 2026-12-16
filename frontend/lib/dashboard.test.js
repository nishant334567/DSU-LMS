import assert from "node:assert/strict";
import { test } from "node:test";
import {
  fetchDashboard,
  fetchCourseDocuments,
  fetchDocumentStatus,
  resumeQuizSession,
  startQuizSession,
  submitQuizAnswer,
  uploadCourseDocument,
} from "./api.js";
import { formatPercentage, overallPerformance } from "./format.js";

test("course document requests use LMS endpoints and report failures", async () => {
  const originalFetch = globalThis.fetch;
  const requests = [];
  try {
    globalThis.fetch = async (url, options) => {
      requests.push({ url, options });
      return { ok: true, json: async () => ({ status: "QUEUED" }) };
    };
    const pdf = new Blob(["%PDF-test"], { type: "application/pdf" });
    await uploadCourseDocument("session", "course/a", "topic", "Stacks", pdf);
    await uploadCourseDocument("session", "course/a", "course", "", pdf);
    await fetchCourseDocuments("session", "course/a");
    await fetchDocumentStatus("session", "course/a", "doc/a");
    assert.equal(requests[0].url, "/api/v1/courses/course%2Fa/documents");
    assert.equal(requests[0].options.headers.Authorization, "Bearer session");
    assert.equal(requests[0].options.body.get("topic_id"), "Stacks");
    assert.equal(requests[0].options.body.get("scope"), "topic");
    assert.equal(await requests[0].options.body.get("file").text(), "%PDF-test");
    assert.equal(requests[1].options.body.get("scope"), "course");
    assert.equal(requests[1].options.body.has("topic_id"), false);
    assert.equal(requests[3].url, "/api/v1/courses/course%2Fa/documents/doc%2Fa/status");
    globalThis.fetch = async () => ({ ok: false, json: async () => ({ detail: "No access" }) });
    await assert.rejects(fetchCourseDocuments("session", "course/a"), /No access/);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("performance weights published marks and handles no results", () => {
  assert.equal(overallPerformance([
    { marks_obtained: 8, max_marks: 10 },
    { marks_obtained: 30, max_marks: 50 },
  ]), 38 / 60 * 100);
  assert.equal(overallPerformance([{ marks_obtained: 0, max_marks: 0 }]), null);
  assert.equal(formatPercentage(null), "—");
  assert.equal(formatPercentage(0), "0%");
});

test("dashboard requests encode student IDs and report failures", async () => {
  const originalFetch = globalThis.fetch;
  try {
    let url;
    globalThis.fetch = async (value) => {
      url = value;
      return { ok: true, json: async () => ({ student: { name: "Test" } }) };
    };
    assert.deepEqual(await fetchDashboard("a/b"), { student: { name: "Test" } });
    assert.equal(url, "/api/v1/students/a%2Fb/dashboard");

    globalThis.fetch = async () => ({ ok: false, status: 404 });
    await assert.rejects(fetchDashboard("missing"), /Student not found/);
    globalThis.fetch = async () => ({ ok: false, status: 500 });
    await assert.rejects(fetchDashboard("id"), /Could not load/);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("quiz resume helper encodes IDs and surfaces API errors", async () => {
  const originalFetch = globalThis.fetch;
  try {
    let url;
    const session = {
      session_id: "session/a",
      question: { question_id: "question-1" },
    };
    globalThis.fetch = async (value) => {
      url = value;
      return { ok: true, json: async () => session };
    };

    assert.deepEqual(
      await resumeQuizSession("session/a", "student 1"),
      session,
    );
    assert.equal(
      url,
      "/api/v1/quiz/sessions/session%2Fa?student_id=student%201",
    );

    globalThis.fetch = async () => ({
      ok: false,
      json: async () => ({ detail: "Student does not own this quiz session" }),
    });
    await assert.rejects(
      resumeQuizSession("session/a", "student-2"),
      /Student does not own this quiz session/,
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("quiz API helpers send the expected requests and surface API errors", async () => {
  const originalFetch = globalThis.fetch;
  const requests = [];
  try {
    globalThis.fetch = async (url, options) => {
      requests.push({ url, options });
      return {
        ok: true,
        json: async () => ({ session_id: "session-1" }),
      };
    };

    assert.deepEqual(
      await startQuizSession({
        studentId: "student-1",
        courseId: "course-1",
        topic: "Loops",
        maximumQuestions: 5,
      }),
      { session_id: "session-1" },
    );
    await submitQuizAnswer("session/a", {
      studentId: "student-1",
      questionId: "question-1",
      selectedOption: 2,
    });

    assert.equal(requests[0].url, "/api/v1/quiz/sessions");
    assert.deepEqual(JSON.parse(requests[0].options.body), {
      student_id: "student-1",
      course_id: "course-1",
      topic: "Loops",
      maximum_questions: 5,
    });
    assert.equal(
      requests[1].url,
      "/api/v1/quiz/sessions/session%2Fa/answers",
    );
    assert.deepEqual(JSON.parse(requests[1].options.body), {
      student_id: "student-1",
      question_id: "question-1",
      selected_option: 2,
    });

    globalThis.fetch = async () => ({
      ok: false,
      json: async () => ({ detail: "Quiz session not found" }),
    });
    await assert.rejects(
      submitQuizAnswer("missing", {
        studentId: "student-1",
        questionId: "question-1",
        selectedOption: 0,
      }),
      /Quiz session not found/,
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});
