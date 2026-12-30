// The student's dashboard page.

import { CoursePerformance, Overview, RecentActivity, TopicMastery, UpcomingAssessments, Welcome } from "./DashboardSections";
import { QuizExperience } from "./QuizExperience";

/** Lay out the dashboard sections; their ids are the navigation panel's targets. */
export function StudentDashboard({ dashboard, token, quizProgress, onQuizComplete }) {
  return (
    <>
      <Welcome student={dashboard.student} />
      <div id="overview"><Overview attendance={dashboard.overall_attendance_percentage} courses={dashboard.enrolled_courses} performance={dashboard.course_performance} /></div>
      <div id="practice-quiz">
        <QuizExperience
          studentId={dashboard.student._id}
          token={token}
          courses={dashboard.enrolled_courses}
          progress={quizProgress}
          onComplete={onQuizComplete}
        />
      </div>
      <div className="dashboard-grid">
        <div className="dashboard-column">
          <div id="course-performance"><CoursePerformance courses={dashboard.course_performance} /></div>
          <div id="recent-activity"><RecentActivity events={dashboard.recent_learning_activity} /></div>
        </div>
        <div className="dashboard-column">
          <div id="assessments"><UpcomingAssessments assessments={dashboard.upcoming_assessments} /></div>
          <div id="topic-mastery"><TopicMastery progress={quizProgress} /></div>
        </div>
      </div>
    </>
  );
}
