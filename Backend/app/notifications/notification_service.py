from datetime import datetime, timedelta, timezone
from typing import Protocol
from dateutil import parser as date_parser
from supabase import Client


class NotificationChannel(Protocol):
    """Modular channel interface so email or Twilio IVR providers can be plugged in later."""

    def send(self, *, user_id: str, title: str, message: str, notification_type: str) -> None: ...


class InAppNotificationChannel:
    def __init__(self, supabase: Client):
        self.supabase = supabase

    def already_sent(self, user_id: str, notification_type: str, title: str, message_marker: str) -> bool:
        existing = (
            self.supabase.table("notifications")
            .select("notification_id, message")
            .eq("user_id", user_id)
            .eq("notification_type", notification_type)
            .eq("title", title)
            .execute()
            .data
            or []
        )
        return any(message_marker in (row.get("message") or "") for row in existing)

    def send(
        self,
        *,
        user_id: str,
        title: str,
        message: str,
        notification_type: str,
        dedupe_marker: str | None = None,
    ) -> bool:
        marker = dedupe_marker or message
        if self.already_sent(user_id, notification_type, title, marker):
            return False

        self.supabase.table("notifications").insert(
            {
                "user_id": user_id,
                "title": title,
                "message": message,
                "notification_type": notification_type,
                "is_read": False,
            }
        ).execute()
        return True


def _record_ivr_call_intent(
    supabase: Client,
    *,
    parent_id: str,
    student_id: str,
    assignment_id: str,
    phone_number: str,
) -> bool:
    existing = (
        supabase.table("ivr_calls")
        .select("call_id")
        .eq("parent_id", parent_id)
        .eq("student_id", student_id)
        .eq("assignment_id", assignment_id)
        .limit(1)
        .execute()
        .data
    )
    if existing:
        return False

    supabase.table("ivr_calls").insert(
        {
            "parent_id": parent_id,
            "student_id": student_id,
            "assignment_id": assignment_id,
            "phone_number": phone_number or "N/A",
            "call_status": "queued_in_app",
            "call_time": datetime.now(timezone.utc).isoformat(),
        }
    ).execute()
    return True


def process_deadline_reminders_and_overdue(supabase: Client) -> dict:
    """
    Scan all assignments for:
      1) Upcoming deadlines (within next 24h) -> remind unsubmitted students.
      2) Overdue deadlines (due_date < now) -> notify unsubmitted students & their parents (+ log IVR intent).
    """
    now = datetime.now(timezone.utc)
    reminder_window_end = now + timedelta(hours=24)

    assignments = (
        supabase.table("assignments")
        .select("assignment_id, class_id, title, due_date, classes(class_name, section)")
        .execute()
        .data
        or []
    )
    if not assignments:
        return {"reminders_sent": 0, "student_overdue_sent": 0, "parent_alerts_sent": 0, "ivr_logged": 0}

    channel = InAppNotificationChannel(supabase)
    reminders_sent = 0
    student_overdue_sent = 0
    parent_alerts_sent = 0
    ivr_logged = 0

    for a in assignments:
        aid = str(a["assignment_id"])
        cid = str(a["class_id"])
        title = a["title"]
        cls = a.get("classes") or {}
        class_label = f"{cls.get('class_name', 'Class')} ({cls.get('section', '')})".strip()

        try:
            due_dt = date_parser.isoparse(a["due_date"])
            if due_dt.tzinfo is None:
                due_dt = due_dt.replace(tzinfo=timezone.utc)
        except Exception:
            continue

        is_overdue = due_dt < now
        is_upcoming = now <= due_dt <= reminder_window_end
        if not is_overdue and not is_upcoming:
            continue

        enrollments = (
            supabase.table("enrollments")
            .select("student_id, students(student_id, user_id, users(user_id, full_name))")
            .eq("class_id", cid)
            .execute()
            .data
            or []
        )
        submissions = (
            supabase.table("submissions")
            .select("student_id")
            .eq("assignment_id", aid)
            .execute()
            .data
            or []
        )
        submitted_students = {str(s["student_id"]) for s in submissions}

        for enr in enrollments:
            sid = str(enr["student_id"])
            if sid in submitted_students:
                continue

            student = enr.get("students") or {}
            student_user = student.get("users") or {}
            student_user_id = str(student.get("user_id") or student_user.get("user_id") or "")
            student_name = student_user.get("full_name") or "Your child"
            if not student_user_id:
                continue

            due_display = due_dt.strftime("%Y-%m-%d %H:%M UTC")

            if is_upcoming:
                msg = (
                    f"Reminder: '{title}' for {class_label} is due on {due_display}. "
                    f"[assignment:{aid}]"
                )
                if channel.send(
                    user_id=student_user_id,
                    title="Upcoming Assignment Deadline",
                    message=msg,
                    notification_type="deadline_reminder",
                    dedupe_marker=f"[assignment:{aid}]",
                ):
                    reminders_sent += 1

            if is_overdue:
                s_msg = (
                    f"Overdue: You have not submitted '{title}' for {class_label}. "
                    f"The deadline ({due_display}) has passed. [assignment:{aid}]"
                )
                if channel.send(
                    user_id=student_user_id,
                    title="Assignment Overdue",
                    message=s_msg,
                    notification_type="assignment_overdue",
                    dedupe_marker=f"[assignment:{aid}]",
                ):
                    student_overdue_sent += 1

                # Notify all associated parents
                links = (
                    supabase.table("student_parents")
                    .select("parent_id, parents(parent_id, user_id, users(user_id, full_name, phone))")
                    .eq("student_id", sid)
                    .execute()
                    .data
                    or []
                )
                for link in links:
                    parent = link.get("parents") or {}
                    parent_user = parent.get("users") or {}
                    parent_id = str(link["parent_id"])
                    parent_user_id = str(parent.get("user_id") or parent_user.get("user_id") or "")
                    parent_phone = parent_user.get("phone") or "N/A"
                    if not parent_user_id:
                        continue

                    p_msg = (
                        f"Your child {student_name} has not submitted the {title} assignment "
                        f"({class_label}). The submission deadline ({due_display}) has passed. "
                        f"Please remind your child to complete the assignment. "
                        f"[student:{sid}][assignment:{aid}]"
                    )
                    if channel.send(
                        user_id=parent_user_id,
                        title="Child Assignment Overdue Alert",
                        message=p_msg,
                        notification_type="parent_overdue_alert",
                        dedupe_marker=f"[student:{sid}][assignment:{aid}]",
                    ):
                        parent_alerts_sent += 1

                    if _record_ivr_call_intent(
                        supabase,
                        parent_id=parent_id,
                        student_id=sid,
                        assignment_id=aid,
                        phone_number=parent_phone,
                    ):
                        ivr_logged += 1

    return {
        "reminders_sent": reminders_sent,
        "student_overdue_sent": student_overdue_sent,
        "parent_alerts_sent": parent_alerts_sent,
        "ivr_logged": ivr_logged,
    }


def list_user_notifications(supabase: Client, user_id: str) -> dict:
    rows = (
        supabase.table("notifications")
        .select("*")
        .eq("user_id", user_id)
        .order("created_at", desc=True)
        .limit(100)
        .execute()
        .data
        or []
    )
    unread_count = sum(1 for r in rows if not r.get("is_read"))
    return {
        "unread_count": unread_count,
        "notifications": rows,
    }


def mark_notification_read(supabase: Client, notification_id: str, user_id: str) -> dict:
    res = (
        supabase.table("notifications")
        .update({"is_read": True})
        .eq("notification_id", notification_id)
        .eq("user_id", user_id)
        .execute()
    )
    return res.data[0] if res.data else {}


def mark_all_notifications_read(supabase: Client, user_id: str) -> dict:
    res = (
        supabase.table("notifications")
        .update({"is_read": True})
        .eq("user_id", user_id)
        .eq("is_read", False)
        .execute()
    )
    return {"updated": len(res.data or [])}
