"use client";

// Faculty heatmap of every student's mastery of every topic in a course.

import { useEffect, useState } from "react";
import { fetchMasteryHeatmap } from "../lib/api";
import { formatMastery, MASTERY_LEVELS } from "../lib/format";
import { Card, EmptyState, ErrorNotice, SectionHeader } from "./ui";

const TIERS = ["beginning", "developing", "proficient", null];

/** Return the display name of a mastery level. */
const levelLabel = (level) => MASTERY_LEVELS[level] || "Not started";

/** The class mastery page of one course. */
export function ClassMastery({ course, token, onBack }) {
  const [heatmap, setHeatmap] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    fetchMasteryHeatmap(token, course._id, controller.signal)
      .then(setHeatmap)
      .catch((err) => {
        if (!controller.signal.aborted) setError(err.message);
      });
    return () => controller.abort();
  }, [course._id, token]);

  return (
    <Card>
      <button className="quiz-secondary-button" onClick={onBack} type="button">← Back to courses</button>
      <SectionHeader
        eyebrow="CLASS INTELLIGENCE"
        title={`${course.code} · Concept mastery`}
        description="Each student's mastery per topic, updated after every quiz answer."
      />
      <ErrorNotice>{error}</ErrorNotice>
      {!heatmap && !error && <EmptyState>Loading class mastery…</EmptyState>}
      {heatmap && (heatmap.students.length === 0
        ? <EmptyState>No students in this course's department yet.</EmptyState>
        : <Heatmap heatmap={heatmap} />)}
    </Card>
  );
}

/** The heatmap table with its legend and callout. */
function Heatmap({ heatmap }) {
  const struggling = strugglingTopic(heatmap.topic_summary);
  return (
    <>
      {struggling && (
        <div className="notice heat-callout" role="status">
          {Math.round(struggling.beginning_share * 100)}% of students who have started <strong>{struggling.topic}</strong> are still getting started.
        </div>
      )}
      <div className="heat-legend">
        {TIERS.map((level) => (
          <span key={level || "none"}><i className={`heat-swatch is-${level || "none"}`} />{levelLabel(level)}</span>
        ))}
      </div>
      <div className="heat-scroll">
        <table className="heat-table">
          <thead>
            <tr>
              <th scope="col">Student</th>
              {heatmap.topics.map((topic) => <th scope="col" key={topic}>{topic}</th>)}
            </tr>
          </thead>
          <tbody>
            {TIERS.map((tier) => {
              const rows = heatmap.students.filter((row) => row.tier === tier);
              return rows.length > 0 && (
                <TierGroup key={tier || "none"} tier={tier} rows={rows} columns={heatmap.topics.length + 1} />
              );
            })}
          </tbody>
          <tfoot>
            <tr>
              <th scope="row">Still getting started</th>
              {heatmap.topic_summary.map((summary) => (
                <td key={summary.topic}>
                  {summary.beginning_share == null ? "—" : `${Math.round(summary.beginning_share * 100)}% of ${summary.students_started}`}
                </td>
              ))}
            </tr>
          </tfoot>
        </table>
      </div>
    </>
  );
}

/** The rows of students in one mastery tier. */
function TierGroup({ tier, rows, columns }) {
  return (
    <>
      <tr className="heat-tier"><th colSpan={columns} scope="rowgroup">{levelLabel(tier)} · {rows.length}</th></tr>
      {rows.map((row) => (
        <tr key={row.student_id}>
          <th scope="row">{row.name}</th>
          {row.cells.map((cell) => (
            <td className={`heat-cell is-${cell.level || "none"}`} key={cell.topic} title={cellTitle(cell)}>
              {formatMastery(cell.mastery)}
            </td>
          ))}
        </tr>
      ))}
    </>
  );
}

/** Return the topic with the largest share of students still getting started. */
function strugglingTopic(summaries) {
  return summaries
    .filter((summary) => summary.beginning_share > 0)
    .sort((a, b) => b.beginning_share - a.beginning_share)[0];
}

/** Return a cell's tooltip. */
function cellTitle(cell) {
  const latest = cell.latest_result;
  const score = latest ? `, last quiz ${latest.correct_answers}/${latest.total_questions}` : "";
  return `${cell.topic}: ${levelLabel(cell.level)}${score}`;
}
