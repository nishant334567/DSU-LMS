// The sections of the student dashboard.

import { formatDate, formatEvent, formatMastery, formatPercentage, MASTERY_LEVELS, overallPerformance } from "../lib/format";
import { Badge, Banner, Card, EmptyState, ProfileDetails, SectionHeader, Stat } from "./ui";

/** Greet the student with their profile details. */
export function Welcome({ student }) {
  const firstName = student.name?.trim().split(/\s+/)[0] || "student";
  return (
    <Banner eyebrow="YOUR LEARNING SPACE" title={`Welcome back, ${firstName}`} sparkles>
      <p>A little progress every day adds up. Here&apos;s where your learning stands.</p>
      <ProfileDetails items={[student.program, `Semester ${student.semester}`, student.department]} />
    </Banner>
  );
}

/** Attendance, course count and overall performance. */
export function Overview({ attendance, courses, performance }) {
  return (
    <section className="overview" aria-label="Overview statistics">
      <Stat label="Overall attendance" value={formatPercentage(attendance)} detail="Across recorded sessions" icon="◷" />
      <Stat label="Enrolled courses" value={courses.length} detail="Your active courses" icon="▤" />
      <Stat label="Assessment performance" value={formatPercentage(overallPerformance(performance))} detail="Based on published marks" icon="↗" />
    </section>
  );
}

/** Published marks per course. */
export function CoursePerformance({ courses }) {
  return (
    <Card className="performance-card">
      <SectionHeader eyebrow="YOUR PROGRESS" title="Course performance" description="A snapshot of your published assessment results." aside={<span className="header-symbol" aria-hidden="true">↗</span>} />
      {courses.length === 0 ? <EmptyState>No course performance available yet.</EmptyState> : (
        <div className="course-list">
          {courses.map((course) => (
            <div className="course-row" key={course.course_id}>
              <div className="course-info">
                <div>
                  <p className="course-name">{course.course_name}</p>
                  <span className="course-code">{course.course_id} · {course.max_marks ? `${course.marks_obtained} / ${course.max_marks} marks` : "No published results"}</span>
                </div>
                <strong className="course-score">{formatPercentage(course.percentage)}</strong>
              </div>
              {course.percentage != null && (
                <div className="progress-track" role="progressbar" aria-label={`${course.course_name} performance`} aria-valuenow={course.percentage} aria-valuemin="0" aria-valuemax="100">
                  <span style={{ width: `${Math.min(100, Math.max(0, course.percentage))}%` }} />
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </Card>
  );
}

/** Assessments still ahead. */
export function UpcomingAssessments({ assessments }) {
  return (
    <Card>
      <SectionHeader eyebrow="WHAT'S NEXT" title="Upcoming assessments" description="Keep an eye on what’s ahead." />
      {assessments.length === 0 ? <EmptyState>No upcoming assessments right now.</EmptyState> : (
        <div className="item-list">
          {assessments.map((assessment) => (
            <div className="assessment-item" key={assessment.assessment_id}>
              <span className="item-icon calendar-icon" aria-hidden="true">▦</span>
              <div className="item-copy">
                <p className="item-title">{assessment.title}</p>
                <p className="item-meta">{assessment.course_name} · {formatDate(assessment.due_at || assessment.scheduled_at)}</p>
              </div>
              <Badge>{assessment.type}</Badge>
            </div>
          ))}
        </div>
      )}
    </Card>
  );
}

/** Mastery of every topic the student has started. */
export function TopicMastery({ progress }) {
  const started = progress.filter((row) => row.mastery != null);
  return (
    <Card className="mastery-card">
      <SectionHeader eyebrow="ROOM TO GROW" title="Topic mastery" description="Updated after every quiz answer." />
      {started.length === 0 ? <EmptyState>Take a topic quiz to see your mastery here.</EmptyState> : (
        <div className="course-list">
          {started.map((row) => <TopicMasteryRow key={`${row.course_id}:${row.topic}`} row={row} />)}
        </div>
      )}
    </Card>
  );
}

/** One topic's mastery and last quiz. */
function TopicMasteryRow({ row }) {
  const latest = row.latest_result;
  const percent = Math.round(row.mastery * 100);
  return (
    <div className="course-row">
      <div className="course-info">
        <div>
          <p className="course-name">{row.topic}</p>
          <span className="course-code">
            {row.course_name}
            {latest && ` · Last quiz ${latest.correct_answers}/${latest.total_questions} on ${formatDate(latest.completed_at)}`}
          </span>
        </div>
        <div className="mastery-score">
          <strong className="course-score">{formatMastery(row.mastery)}</strong>
          <span className={`mastery-level is-${row.level}`}>{MASTERY_LEVELS[row.level]}</span>
        </div>
      </div>
      <div className="progress-track" role="progressbar" aria-label={`${row.topic} mastery`} aria-valuenow={percent} aria-valuemin="0" aria-valuemax="100">
        <span className={`is-${row.level}`} style={{ width: `${percent}%` }} />
      </div>
    </div>
  );
}

/** The latest learning events. */
export function RecentActivity({ events }) {
  return (
    <Card>
      <SectionHeader eyebrow="YOUR LEARNING JOURNEY" title="Recent activity" description="The latest steps in your learning." />
      {events.length === 0 ? <EmptyState>No recent learning activity yet.</EmptyState> : (
        <div className="item-list activity-list">
          {events.map((event) => (
            <div className="activity-item" key={event.event_id}>
              <span className="activity-dot" aria-hidden="true" />
              <div className="item-copy">
                <p className="item-title activity-title">{formatEvent(event.event_type)}</p>
                <p className="item-meta">{event.resource_title || event.course_name || event.course_id}</p>
              </div>
              <span className="activity-date">{formatDate(event.timestamp)}</span>
            </div>
          ))}
        </div>
      )}
    </Card>
  );
}
