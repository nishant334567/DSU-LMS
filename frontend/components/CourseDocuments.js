"use client";

import { useEffect, useRef, useState } from "react";
import { fetchCourseDocuments, fetchDocumentStatus, uploadCourseDocument } from "../lib/api";
import { Card, SectionHeader } from "./ui";

const TERMINAL_STATUSES = new Set(["COMPLETED", "FAILED", "DISCARDED", "QUARANTINED"]);
const MAX_PDF_SIZE = 15 * 1024 * 1024;

export function CourseDocuments({ course, token, onBack }) {
  const [scope, setScope] = useState("course");
  const [topic, setTopic] = useState(course.topics?.[0] || "");
  const [documents, setDocuments] = useState([]);
  const [files, setFiles] = useState([]);
  const [uploading, setUploading] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [statusError, setStatusError] = useState("");
  const [notice, setNotice] = useState("");
  const fileInput = useRef(null);

  useEffect(() => {
    const controller = new AbortController();
    fetchCourseDocuments(token, course._id, controller.signal)
      .then(setDocuments)
      .catch((err) => {
        if (!controller.signal.aborted) setError(err.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [course._id, token]);

  useEffect(() => {
    const pending = documents.filter((doc) => !TERMINAL_STATUSES.has(doc.status));
    if (!pending.length) return;
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      const results = await Promise.allSettled(
        pending.map((doc) => fetchDocumentStatus(token, course._id, doc.document_id, controller.signal)),
      );
      if (controller.signal.aborted) return;
      const updates = new Map();
      let failed = false;
      results.forEach((result) => {
        if (result.status === "fulfilled") updates.set(result.value.document_id, result.value);
        else failed = true;
      });
      setDocuments((current) => current.map((doc) => updates.has(doc.document_id) ? { ...doc, ...updates.get(doc.document_id) } : doc));
      setStatusError(failed ? "Some statuses could not be refreshed. Retrying shortly." : "");
    }, 5000);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [documents, course._id, token]);

  async function handleUpload(event) {
    event.preventDefault();
    setError("");
    setNotice("");
    if (!files.length) {
      setError("Choose at least one PDF.");
      return;
    }
    setUploading(true);
    const errors = [];
    let accepted = 0;
    for (const file of files) {
      if (file.size > MAX_PDF_SIZE) {
        errors.push(`${file.name}: PDF must be 15 MB or smaller.`);
        continue;
      }
      try {
        const document = await uploadCourseDocument(token, course._id, scope, topic, file);
        setDocuments((current) => [document, ...current]);
        accepted += 1;
      } catch (err) {
        errors.push(`${file.name}: ${err.message}`);
      }
    }
    if (accepted) setNotice(`${accepted} PDF${accepted === 1 ? "" : "s"} queued for processing. Processing must complete before retrieval.`);
    if (errors.length) setError(errors.join(" "));
    setFiles([]);
    if (fileInput.current) fileInput.current.value = "";
    setUploading(false);
  }

  return (
    <Card>
      <button className="quiz-secondary-button" onClick={onBack} type="button" disabled={uploading}>← Back to courses</button>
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
            <select value={scope} onChange={(event) => setScope(event.target.value)} disabled={uploading}>
              <option value="course">Entire course</option>
              <option value="topic">Specific topic</option>
            </select>
          </label>
          {scope === "topic" && (
            <label>
              Topic for these PDFs
              <select value={topic} onChange={(event) => setTopic(event.target.value)} required disabled={uploading}>
                {(course.topics || []).map((item) => <option key={item} value={item}>{item}</option>)}
              </select>
            </label>
          )}
          <label>
            PDF files
            <input ref={fileInput} type="file" accept=".pdf,application/pdf" multiple required disabled={uploading} onChange={(event) => setFiles(Array.from(event.target.files || []))} />
          </label>
        </div>
        <div><button className="quiz-primary-button" disabled={loading || uploading || (scope === "topic" && !topic)} type="submit">{uploading ? "Uploading…" : "Upload PDFs"}</button></div>
      </form>
      <div className="document-list">
        <h3>Uploaded documents</h3>
        {statusError && <p className="document-error" role="alert">{statusError}</p>}
        {loading ? <p className="empty-state">Loading documents…</p> : documents.length === 0 ? <p className="empty-state">No documents uploaded yet.</p> : (
          <div className="quiz-course-list">
            {documents.map((doc) => (
              <div className="quiz-course" key={doc.document_id}>
                <p className="quiz-course-title">{doc.filename}</p>
                <p className="item-meta">{doc.scope === "course" ? "Entire course" : doc.topic_id} · {doc.status.replaceAll("_", " ")}{doc.chunk_count != null ? ` · ${doc.chunk_count} chunks` : ""}</p>
                {doc.error && <p className="document-error">{doc.error}</p>}
              </div>
            ))}
          </div>
        )}
      </div>
    </Card>
  );
}
