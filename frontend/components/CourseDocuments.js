"use client";

// A course's documents: upload, replace and delete PDFs, follow their processing,
// and open one to review the questions generated from it.

import { useCallback, useEffect, useRef, useState } from "react";
import {
  deleteCourseDocument,
  fetchCourseDocuments,
  fetchDocumentStatus,
  replaceCourseDocument,
  uploadCourseDocument,
} from "../lib/api";
import { QuestionReview } from "./QuestionReview";
import { Card, SectionHeader } from "./ui";

const TERMINAL_STATUSES = new Set(["COMPLETED", "FAILED", "DISCARDED", "QUARANTINED"]);
const MAX_PDF_SIZE = 15 * 1024 * 1024;
const STATUS_ERROR = "Some statuses could not be refreshed. Retrying shortly.";

/** Whether a document is still being processed or having its questions generated. */
function isInProgress(doc) {
  return !TERMINAL_STATUSES.has(doc.status) || doc.question_bank?.status === "queued";
}

/** The Documents page of one course. */
export function CourseDocuments({ course, token, onBack }) {
  const [scope, setScope] = useState("course");
  const [topic, setTopic] = useState(course.topics?.[0] || "");
  const [documents, setDocuments] = useState([]);
  const [openDocument, setOpenDocument] = useState(null);
  const [files, setFiles] = useState([]);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [statusError, setStatusError] = useState("");
  const [notice, setNotice] = useState("");
  const fileInput = useRef(null);

  const loadDocuments = useCallback(
    async (signal) => {
      const latest = await fetchCourseDocuments(token, course._id, signal);
      if (!signal?.aborted) setDocuments(latest);
    },
    [course._id, token],
  );

  useEffect(() => {
    if (openDocument) return; // reload when faculty come back, so counts are current
    const controller = new AbortController();
    loadDocuments(controller.signal)
      .catch((err) => {
        if (!controller.signal.aborted) setError(err.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [loadDocuments, openDocument]);

  // Poll while any document is being processed or having its questions generated.
  useEffect(() => {
    if (openDocument || !documents.some(isInProgress)) return;
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const checks = await Promise.allSettled(
          documents
            .filter((doc) => !TERMINAL_STATUSES.has(doc.status))
            .map((doc) => fetchDocumentStatus(token, course._id, doc.document_id, controller.signal)),
        );
        await loadDocuments(controller.signal);
        if (controller.signal.aborted) return;
        setStatusError(checks.some((check) => check.status === "rejected") ? STATUS_ERROR : "");
      } catch {
        if (controller.signal.aborted) return;
        setStatusError(STATUS_ERROR);
        setDocuments((current) => [...current]); // schedules the next poll
      }
    }, 5000);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [documents, course._id, token, loadDocuments, openDocument]);

  /** Run a replace or delete after confirmation, then refresh the list. */
  async function changeDocument(question, action) {
    if (!window.confirm(`${question} Its questions will be deleted.`)) return;
    setError("");
    setNotice("");
    setBusy(true);
    try {
      await action();
      await loadDocuments();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleUpload(event) {
    event.preventDefault();
    setError("");
    setNotice("");
    if (!files.length) {
      setError("Choose at least one PDF.");
      return;
    }
    setBusy(true);
    const errors = [];
    let accepted = 0;
    for (const file of files) {
      if (file.size > MAX_PDF_SIZE) {
        errors.push(`${file.name}: PDF must be 15 MB or smaller.`);
        continue;
      }
      try {
        await uploadCourseDocument(token, course._id, scope, topic, file);
        accepted += 1;
      } catch (err) {
        errors.push(`${file.name}: ${err.message}`);
      }
    }
    if (accepted) setNotice(`${accepted} PDF${accepted === 1 ? "" : "s"} queued for processing. Processing must complete before retrieval.`);
    await loadDocuments().catch((err) => errors.push(err.message));
    if (errors.length) setError(errors.join(" "));
    setFiles([]);
    if (fileInput.current) fileInput.current.value = "";
    setBusy(false);
  }

  if (openDocument) {
    return <QuestionReview course={course} document={openDocument} token={token} onBack={() => setOpenDocument(null)} />;
  }

  return (
    <Card>
      <button className="quiz-secondary-button" onClick={onBack} type="button" disabled={busy}>← Back to courses</button>
      <SectionHeader
        eyebrow="COURSE MATERIALS"
        title={`${course.code} · ${course.name}`}
        description="Upload selectable-text PDFs for the entire course or a specific topic. Up to 15 MB per file."
      />
      {error && <div className="notice error-notice" role="alert">{error}</div>}
      {notice && <div className="notice" role="status">{notice}</div>}
      <form className="profile-form" onSubmit={handleUpload}>
        <div className="profile-fields">
          <label>
            Document coverage
            <select value={scope} onChange={(event) => setScope(event.target.value)} disabled={busy}>
              <option value="course">Entire course</option>
              <option value="topic">Specific topic</option>
            </select>
          </label>
          {scope === "topic" && (
            <label>
              Topic for these PDFs
              <select value={topic} onChange={(event) => setTopic(event.target.value)} required disabled={busy}>
                {(course.topics || []).map((item) => <option key={item} value={item}>{item}</option>)}
              </select>
            </label>
          )}
          <label>
            PDF files
            <input ref={fileInput} type="file" accept=".pdf,application/pdf" multiple required disabled={busy} onChange={(event) => setFiles(Array.from(event.target.files || []))} />
          </label>
        </div>
        <div><button className="quiz-primary-button" disabled={loading || busy || (scope === "topic" && !topic)} type="submit">{busy ? "Working…" : "Upload PDFs"}</button></div>
      </form>
      <div className="document-list">
        <h3>Uploaded documents</h3>
        {statusError && <p className="document-error" role="alert">{statusError}</p>}
        {loading ? <p className="empty-state">Loading documents…</p> : documents.length === 0 ? <p className="empty-state">No documents uploaded yet.</p> : (
          <div className="quiz-course-list">
            {documents.map((doc) => (
              <DocumentRow
                key={doc.document_id}
                doc={doc}
                busy={busy}
                onOpen={() => setOpenDocument(doc)}
                onReplace={(file) => changeDocument(`Replace "${doc.filename}" with "${file.name}"?`, () => replaceCourseDocument(token, course._id, doc.document_id, file))}
                onDelete={() => changeDocument(`Delete "${doc.filename}"?`, () => deleteCourseDocument(token, course._id, doc.document_id))}
              />
            ))}
          </div>
        )}
      </div>
    </Card>
  );
}

/** One document with its status, question counts and actions. */
function DocumentRow({ doc, busy, onOpen, onReplace, onDelete }) {
  const { status: questionStatus, failed_topics: failedTopics } = doc.question_bank || {};

  function chooseReplacement(event) {
    const [file] = event.target.files;
    event.target.value = "";
    if (file) onReplace(file);
  }

  return (
    <div className="document-row">
      <div className="course-item-row">
        <div>
          <p className="quiz-course-title">{doc.filename}</p>
          <p className="item-meta">{doc.scope === "course" ? "Entire course" : doc.topic_id} · {doc.status.replaceAll("_", " ")}{doc.chunk_count != null ? ` · ${doc.chunk_count} chunks` : ""}</p>
          <p className="item-meta">
            {questionStatus === "queued" ? "Generating questions…" : `${doc.questions.pending} pending · ${doc.questions.approved} approved`}
          </p>
        </div>
        <div className="auth-actions">
          <button className="course-edit-button" disabled={busy} onClick={onOpen} type="button">Review questions</button>
          <label className="course-edit-button">
            Replace
            <input className="sr-only" type="file" accept=".pdf,application/pdf" disabled={busy} onChange={chooseReplacement} />
          </label>
          <button className="course-edit-button" disabled={busy} onClick={onDelete} type="button">Delete</button>
        </div>
      </div>
      {doc.error && <p className="document-error">{doc.error}</p>}
      {questionStatus === "failed" && <p className="document-error">Could not generate questions for: {failedTopics.join(", ")}</p>}
    </div>
  );
}
