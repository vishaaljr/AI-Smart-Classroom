from datetime import datetime, timedelta, timezone
from supabase import Client

from app.assignments.assignment_service import list_student_assignments
from app.attendance.attendance_service import get_student_attendance
from app.classes.class_services import get_classes_by_student
from app.quizzes.quiz_service import list_my_quiz_attempts


def build_student_dashboard(
    supabase: Client,
    student_id: str,
    user_id: str,
) -> dict:
    classes = get_classes_by_student(supabase, student_id)
    attendance = get_student_attendance(supabase, student_id)
    assignments = list_student_assignments(supabase, student_id)
    quiz_results = list_my_quiz_attempts(supabase, student_id)

    now = datetime.now(timezone.utc)
    upcoming_cutoff = now + timedelta(days=3)

    upcoming = []
    pending = []
    completed = []
    overdue = []

    for a in assignments:
        sub = a.get("submission")
        if sub:
            completed.append(a)
        elif a.get("is_overdue"):
            overdue.append(a)
        else:
            pending.append(a)
            due_str = a.get("due_date")
            if due_str:
                try:
                    due_dt = datetime.fromisoformat(due_str.replace("Z", "+00:00"))
                    if now <= due_dt <= upcoming_cutoff:
                        upcoming.append(a)
                except ValueError:
                    pass

    scores = [float(q.get("score") or 0) for q in quiz_results]
    avg_quiz_score = round(sum(scores) / len(scores), 2) if scores else None

    class_ids = [str(c["class_id"]) for c in classes]
    recent_lectures = []
    if class_ids:
        lectures = (
            supabase.table("lectures")
            .select("lecture_id, class_id, lecture_title, lecture_date, audio_url, lecture_summaries(summary)")
            .in_("class_id", class_ids)
            .order("lecture_date", desc=True)
            .limit(10)
            .execute()
            .data
            or []
        )
        for lec in lectures:
            summaries = lec.pop("lecture_summaries", None)
            summary_text = None
            if isinstance(summaries, list) and summaries:
                summary_text = summaries[0].get("summary")
            elif isinstance(summaries, dict):
                summary_text = summaries.get("summary")
            recent_lectures.append({**lec, "summary": summary_text})

    unread_res = (
        supabase.table("notifications")
        .select("notification_id")
        .eq("user_id", user_id)
        .eq("is_read", False)
        .execute()
    )
    unread_count = len(unread_res.data or [])

    return {
        "enrolled_classes": classes,
        "attendance": {
            "overall_percentage": attendance["overall_percentage"],
            "total_sessions": attendance["total_sessions"],
            "present": attendance["present"],
            "absent": attendance["absent"],
            "late": attendance["late"],
            "per_class": attendance["per_class"],
        },
        "assignments": {
            "upcoming": upcoming,
            "pending": pending,
            "completed": completed,
            "overdue": overdue,
            "counts": {
                "upcoming": len(upcoming),
                "pending": len(pending),
                "completed": len(completed),
                "overdue": len(overdue),
            },
        },
        "quiz_results": quiz_results,
        "academic_performance": {
            "attendance_percentage": attendance["overall_percentage"],
            "average_quiz_score": avg_quiz_score,
            "quizzes_taken": len(quiz_results),
            "assignments_completed": len(completed),
            "assignments_overdue": len(overdue),
        },
        "recent_lectures": recent_lectures,
        "unread_notifications": unread_count,
    }
