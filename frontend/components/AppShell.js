"use client";

// Shared layout for the whole app: header on top, then a collapsible navigation
// panel, the page content, and a collapsible AI tutor panel.

import { useId, useState } from "react";

/** Lay out the header, both side panels and the page content between them. */
export function AppShell({ label, account, navigation, tutor, children }) {
  return (
    <div className="app-shell">
      <header className="site-header">
        <a className="brand" href="/" aria-label="LENA home">
          <span className="brand-mark" aria-hidden="true">✳</span>
          <span>LENA<small>LEARNING ASSISTANT</small></span>
        </a>
        <span className="header-label"><span className="header-label-dot" /> {label}</span>
        <span className="header-school">DSU <span>·</span> {account}</span>
      </header>
      <div className="app-panels">
        <SidePanel side="left" title="Menu"><Navigation sections={navigation} /></SidePanel>
        <div className="center-panel">
          <main className="main-content">{children}</main>
          <footer className="footer"><span>LENA <span className="footer-dot">✳</span> Learning Experience &amp; Nurturing Agent</span><span>Made for curious minds.</span></footer>
        </div>
        <SidePanel side="right" title="AI tutor">{tutor}</SidePanel>
      </div>
    </div>
  );
}

/** A side panel, open by default. Its content stays mounted while collapsed, so a chat is kept. */
function SidePanel({ side, title, children }) {
  const [open, setOpen] = useState(true);
  const contentId = useId();
  const pointsLeft = open === (side === "left");
  return (
    <aside className={`side-panel is-${side}${open ? "" : " is-collapsed"}`} aria-label={title}>
      <div className="side-panel-header">
        {open && <h2>{title}</h2>}
        <button
          aria-controls={contentId}
          aria-expanded={open}
          aria-label={`${open ? "Collapse" : "Expand"} ${title}`}
          className="side-panel-toggle"
          onClick={() => setOpen(!open)}
          type="button"
        >
          {pointsLeft ? "‹" : "›"}
        </button>
      </div>
      <div className="side-panel-content" hidden={!open} id={contentId}>{children}</div>
    </aside>
  );
}

/** Grouped links: an item either jumps to a page section (href) or switches view (onSelect). */
function Navigation({ sections }) {
  return (
    <nav aria-label="Main">
      {sections.map(({ title, items }) => (
        <div className="nav-section" key={title}>
          <p className="eyebrow">{title}</p>
          {items.map(({ label, href, onSelect, active }) => (href
            ? <a className="nav-item" href={href} key={label}>{label}</a>
            : <button aria-current={active ? "page" : undefined} className="nav-item" key={label} onClick={onSelect} type="button">{label}</button>
          ))}
        </div>
      ))}
    </nav>
  );
}
