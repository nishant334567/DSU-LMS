// Formats dates, percentages and mastery for display.

/** Format a percentage with at most two decimals. */
export function formatPercentage(value) {
  return value == null ? "—" : `${Number(value.toFixed(2))}%`;
}

/** Return marks obtained across all courses as a percentage, or null without marks. */
export function overallPerformance(courses) {
  const totals = courses.reduce(
    (sum, course) => ({
      obtained: sum.obtained + course.marks_obtained,
      maximum: sum.maximum + course.max_marks,
    }),
    { obtained: 0, maximum: 0 },
  );
  return totals.maximum ? (totals.obtained / totals.maximum) * 100 : null;
}

/** Format a timestamp as an Indian date. */
export function formatDate(value) {
  if (!value) return "Date unavailable";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Date unavailable";
  return new Intl.DateTimeFormat("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "Asia/Kolkata",
  }).format(date);
}

/** Turn an event type into words. */
export function formatEvent(value) {
  return value.replaceAll("_", " ");
}

export const MASTERY_LEVELS = {
  beginning: "Getting started",
  developing: "Developing",
  proficient: "Proficient",
};

/** Format a mastery probability as a whole percentage. */
export function formatMastery(value) {
  return value == null ? "—" : `${Math.round(value * 100)}%`;
}
