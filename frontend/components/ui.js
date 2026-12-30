// Small building blocks shared by every view.

import { Fragment } from "react";
import { DEPARTMENTS } from "../lib/departments";

/** A bordered panel. */
export function Card({ children, className = "" }) {
  return <section className={`card ${className}`}>{children}</section>;
}

/** A card heading with optional eyebrow, description and side content. */
export function SectionHeader({ eyebrow, title, description, aside }) {
  return (
    <div className="section-header">
      <div>
        {eyebrow && <p className="eyebrow">{eyebrow}</p>}
        <h2>{title}</h2>
        {description && <p className="section-description">{description}</p>}
      </div>
      {aside}
    </div>
  );
}

/** A small status label. */
export function Badge({ children }) {
  return <span className="badge">{children}</span>;
}

/** One headline number. */
export function Stat({ label, value, detail, icon }) {
  return (
    <Card className="stat-card">
      <div className="stat-top">
        <span className="stat-label">{label}</span>
        <span className="stat-icon" aria-hidden="true">{icon}</span>
      </div>
      <strong className="stat-value">{value}</strong>
      <span className="stat-detail">{detail}</span>
    </Card>
  );
}

/** Muted text for empty or loading content. */
export function EmptyState({ children }) {
  return <p className="empty-state">{children}</p>;
}

/** An error message, or nothing without one. */
export function ErrorNotice({ children }) {
  return children ? <div className="notice error-notice" role="alert">{children}</div> : null;
}

/** A large banner with decorative art. */
export function Banner({ eyebrow, title, sparkles = false, children }) {
  return (
    <section className="welcome">
      <div>
        <p className="eyebrow welcome-eyebrow">{eyebrow}</p>
        <h1>{title}<span className="welcome-dot">.</span></h1>
        {children}
      </div>
      <div className="welcome-art" aria-hidden="true">
        <div className="art-orbit" />
        <div className="art-orbit orbit-two" />
        <div className="art-center">✳</div>
        {sparkles && <><span className="art-sparkle sparkle-one">✦</span><span className="art-sparkle sparkle-two">✦</span></>}
      </div>
    </section>
  );
}

/** A row of profile facts separated by dots. */
export function ProfileDetails({ items }) {
  return (
    <div className="profile-details">
      {items.map((item, index) => (
        <Fragment key={index}>
          {index > 0 && <span className="profile-divider" aria-hidden="true" />}
          <span>{item}</span>
        </Fragment>
      ))}
    </div>
  );
}

/** A department dropdown. */
export function DepartmentSelect({ value, onChange }) {
  return (
    <select value={value} onChange={(event) => onChange(event.target.value)} required>
      {DEPARTMENTS.map((department) => <option key={department} value={department}>{department}</option>)}
    </select>
  );
}

/** The dashboard's loading message. */
export function LoadingState() {
  return (
    <div className="notice" role="status">
      <span className="spinner" aria-hidden="true" />
      Loading your learning dashboard…
    </div>
  );
}
