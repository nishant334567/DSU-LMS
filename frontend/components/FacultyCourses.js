"use client";

// Faculty home: the course form and the list of launched courses.

import { useState } from "react";
import { createCourse, updateCourse } from "../lib/api";
import { DEPARTMENTS } from "../lib/departments";
import { Banner, Card, DepartmentSelect, EmptyState, ErrorNotice, ProfileDetails, SectionHeader } from "./ui";

/** Return form values for a course, or for a new one in the given department. */
function courseDraft({ code = "", name = "", department, semester = 1, credits = 3, topics = [] }) {
  return {
    code,
    name,
    department: DEPARTMENTS.includes(department) ? department : DEPARTMENTS[0],
    semester: String(semester),
    credits: String(credits),
    topics: topics.join(", "),
  };
}

/** Manage a faculty member's courses; onSaved receives each saved course and whether it is new. */
export function FacultyCourses({ profile, token, courses, onSaved, onOpen }) {
  const [editingId, setEditingId] = useState(null);
  const [draft, setDraft] = useState(() => courseDraft({ department: profile.department }));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  /** Load a course into the form, or reset the form without one. */
  function editCourse(course) {
    setEditingId(course?._id ?? null);
    setDraft(courseDraft(course ?? { department: profile.department }));
    setError("");
    setNotice("");
  }

  /** Create the course, or save the one being edited. */
  async function handleSubmit(event) {
    event.preventDefault();
    const topics = draft.topics.split(",").map((topic) => topic.trim()).filter(Boolean);
    if (topics.length === 0) {
      setError("Enter at least one topic (comma-separated).");
      return;
    }
    setSaving(true);
    setError("");
    setNotice("");
    const course = {
      ...draft,
      code: draft.code.trim(),
      name: draft.name.trim(),
      semester: Number(draft.semester),
      credits: Number(draft.credits),
      topics,
    };
    try {
      const saved = editingId ? await updateCourse(token, editingId, course) : await createCourse(token, course);
      editCourse(null);
      setNotice(`${editingId ? "Updated" : "Added"} ${saved.code} · ${saved.name}.`);
      onSaved(saved, !editingId);
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <Banner eyebrow="FACULTY PROFILE" title={`Welcome, ${profile.name}`}>
        <ProfileDetails items={[profile._id, profile.department, profile.designation]} />
        <span className="welcome-tag">Courses you add appear for students in that department</span>
      </Banner>
      <div className="dashboard-grid">
        <Card>
          <SectionHeader
            eyebrow={editingId ? "EDIT COURSE" : "LAUNCH COURSE"}
            title={editingId ? "Edit course" : "Add a new course"}
            description="Students in the matching department will see it immediately."
          />
          <ErrorNotice>{error}</ErrorNotice>
          {notice && <div className="notice" role="status">{notice}</div>}
          <form className="profile-form" onSubmit={handleSubmit}>
            <CourseFields draft={draft} onChange={(changes) => setDraft((current) => ({ ...current, ...changes }))} />
            <div className="auth-actions">
              <button className="quiz-primary-button" disabled={saving} type="submit">
                {saving ? "Saving…" : editingId ? "Save changes" : "Add course"}
              </button>
              {editingId && (
                <button className="quiz-secondary-button sign-out-button" disabled={saving} onClick={() => editCourse(null)} type="button">Cancel</button>
              )}
            </div>
          </form>
        </Card>
        <Card>
          <SectionHeader eyebrow="YOUR COURSES" title="Launched courses" description="Courses you created for students." />
          {courses.length === 0 ? <EmptyState>No courses launched yet.</EmptyState> : (
            <div className="quiz-course-list">
              {courses.map((course) => (
                <CourseRow course={course} disabled={saving} key={course._id} onEdit={() => editCourse(course)} onOpen={onOpen} />
              ))}
            </div>
          )}
        </Card>
      </div>
    </>
  );
}

/** The course form's inputs. */
function CourseFields({ draft, onChange }) {
  /** Return the props that bind an input to a draft field. */
  const field = (name) => ({ value: draft[name], onChange: (event) => onChange({ [name]: event.target.value }), required: true });
  return (
    <div className="profile-fields">
      <label>Course code<input {...field("code")} placeholder="e.g. CSE301" /></label>
      <label>Course name<input {...field("name")} placeholder="e.g. Machine Learning" /></label>
      <label>Department<DepartmentSelect value={draft.department} onChange={(department) => onChange({ department })} /></label>
      <label>Semester<input {...field("semester")} type="number" min="1" /></label>
      <label>Credits<input {...field("credits")} type="number" min="1" /></label>
      <label>Topics (comma-separated)<input {...field("topics")} placeholder="e.g. Linear Regression, Decision Trees" /></label>
    </div>
  );
}

/** One launched course with its actions. */
function CourseRow({ course, disabled, onEdit, onOpen }) {
  return (
    <div className="quiz-course">
      <div className="course-item-row">
        <div>
          <p className="quiz-course-title">{course.code} · {course.name}</p>
          <p className="item-meta">{course.department} · Sem {course.semester} · {course.credits} credits</p>
        </div>
        <div className="auth-actions">
          <button className="course-edit-button" onClick={() => onOpen("mastery", course)} type="button">Class mastery</button>
          <button className="course-edit-button" onClick={() => onOpen("documents", course)} type="button">Documents</button>
          <button className="course-edit-button" disabled={disabled} onClick={onEdit} type="button">Edit</button>
        </div>
      </div>
      <p className="item-meta">{(course.topics || []).join(", ")}</p>
    </div>
  );
}
