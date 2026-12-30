"use client";

// First-time profile setup for new students and faculty.

import { useState } from "react";
import { DEPARTMENTS } from "../lib/departments";
import { Card, DepartmentSelect, SectionHeader } from "./ui";

const ROLES = { student: "Student", faculty: "Faculty" };

/** Ask for the user's role and its details, and pass the profile to onSave. */
export function ProfileForm({ email, defaultName, loading, onSave }) {
  const [role, setRole] = useState("student");
  const [name, setName] = useState(defaultName);
  const [department, setDepartment] = useState(DEPARTMENTS[0]);
  const [program, setProgram] = useState("");
  const [semester, setSemester] = useState("1");
  const [designation, setDesignation] = useState("");

  /** Send the shared fields with those of the chosen role. */
  function handleSubmit(event) {
    event.preventDefault();
    onSave({
      role,
      name: name.trim(),
      department,
      ...(role === "student"
        ? { program: program.trim(), semester: Number(semester) }
        : { designation: designation.trim() }),
    });
  }

  return (
    <Card className="profile-card">
      <SectionHeader
        eyebrow="FIRST-TIME SETUP"
        title="Complete your profile"
        description={`Signed in as ${email}. Tell us your role to finish setting up your account.`}
      />
      <form className="profile-form" onSubmit={handleSubmit}>
        <div className="role-toggle" role="group" aria-label="Select role">
          {Object.entries(ROLES).map(([value, label]) => (
            <button className={`role-pill${role === value ? " is-active" : ""}`} key={value} onClick={() => setRole(value)} type="button">
              {label}
            </button>
          ))}
        </div>
        <div className="profile-fields">
          <label>
            Full name
            <input value={name} onChange={(event) => setName(event.target.value)} required />
          </label>
          <label>
            Department
            <DepartmentSelect value={department} onChange={setDepartment} />
          </label>
          {role === "student" ? (
            <>
              <label>
                Program
                <input value={program} onChange={(event) => setProgram(event.target.value)} placeholder="e.g. B.Tech" required />
              </label>
              <label>
                Semester
                <input type="number" min="1" value={semester} onChange={(event) => setSemester(event.target.value)} required />
              </label>
            </>
          ) : (
            <label>
              Designation
              <input value={designation} onChange={(event) => setDesignation(event.target.value)} placeholder="e.g. Assistant Professor" required />
            </label>
          )}
        </div>
        <button className="quiz-primary-button" disabled={loading} type="submit">{loading ? "Saving…" : "Save profile"}</button>
      </form>
    </Card>
  );
}
