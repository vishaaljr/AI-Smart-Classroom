"""
End-to-end verification test suite for AI Smart Classroom.
Tests Phases 2-8 against the FastAPI app and live Supabase + Groq services,
and cleans up all temporary test data afterwards.
"""

import io
import os
import sys
import uuid
import wave
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi.testclient import TestClient
from app.main import app
from app.core.supabase_client import supabase_admin, supabase_db
from app.notifications.notification_service import process_deadline_reminders_and_overdue


def make_silent_wav_bytes(duration_sec: float = 0.5) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x00\x00" * int(16000 * duration_sec))
    return buf.getvalue()


def run_e2e_tests() -> None:
    client = TestClient(app)
    tag = uuid.uuid4().hex[:8]
    pw = "TestPass123!"

    created_user_ids: list[str] = []
    created_class_ids: list[str] = []
    created_lecture_ids: list[str] = []
    created_assignment_ids: list[str] = []
    created_quiz_ids: list[str] = []

    try:
        # 1. Static frontend & health checks
        assert client.get("/health").status_code == 200
        for page in ["/", "/index.html", "/teacher-dashboard.html", "/student-dashboard.html", "/parent-dashboard.html", "/api.js"]:
            r = client.get(page)
            assert r.status_code == 200, f"Frontend page {page} failed: {r.status_code}"

        # 2. Unauthenticated & invalid token checks
        assert client.get("/auth/api/me").status_code in (401, 403)
        assert client.get("/auth/api/me", headers={"Authorization": "Bearer bad.jwt"}).status_code == 401

        # 3. Register Teacher, 2 Students, Parent
        t_email = f"e2e_teacher_{tag}@example.com"
        s1_email = f"e2e_student1_{tag}@example.com"
        s2_email = f"e2e_student2_{tag}@example.com"
        p_email = f"e2e_parent_{tag}@example.com"

        for payload in [
            {"full_name": "E2E Teacher", "email": t_email, "phone": "9000000101", "password": pw, "role": "teacher", "employee_id": f"E2E_EMP_{tag}", "department": "CSE"},
            {"full_name": "E2E Student One", "email": s1_email, "phone": "9000000102", "password": pw, "role": "student", "roll_number": f"E2E_R1_{tag}"},
            {"full_name": "E2E Student Two", "email": s2_email, "phone": "9000000103", "password": pw, "role": "student", "roll_number": f"E2E_R2_{tag}"},
            {"full_name": "E2E Parent", "email": p_email, "phone": "9000000104", "password": pw, "role": "parent", "occupation": "Architect", "student_roll_number": f"E2E_R1_{tag}", "relationship": "Mother"},
        ]:
            res = client.post("/auth/api/register", json=payload)
            assert res.status_code == 200, f"Register failed for {payload['role']}: {res.text}"
            created_user_ids.append(res.json()["user_id"])

        # 4. Login all 3 roles & verify /auth/api/me
        t_login = client.post("/auth/api/login", json={"email": t_email, "password": pw}).json()
        s1_login = client.post("/auth/api/login", json={"email": s1_email, "password": pw}).json()
        s2_login = client.post("/auth/api/login", json={"email": s2_email, "password": pw}).json()
        p_login = client.post("/auth/api/login", json={"email": p_email, "password": pw}).json()

        t_hdr = {"Authorization": f"Bearer {t_login['access_token']}"}
        s1_hdr = {"Authorization": f"Bearer {s1_login['access_token']}"}
        s2_hdr = {"Authorization": f"Bearer {s2_login['access_token']}"}
        p_hdr = {"Authorization": f"Bearer {p_login['access_token']}"}

        s1_id = s1_login["profile"]["student_id"]
        s2_id = s2_login["profile"]["student_id"]
        p_id = p_login["profile"]["parent_id"]

        assert client.get("/auth/api/me", headers=t_hdr).json()["user"]["role"] == "teacher"
        assert client.get("/auth/api/me", headers=s1_hdr).json()["user"]["role"] == "student"
        p_me = client.get("/auth/api/me", headers=p_hdr).json()
        assert p_me["user"]["role"] == "parent" and len(p_me["children"]) == 1

        # 5. Class creation & enrollment + RBAC checks
        cls_res = client.post("/api/classes", headers=t_hdr, json={"class_name": "DBMS", "section": "A", "academic_year": "2026-2027"})
        assert cls_res.status_code == 201, cls_res.text
        class_id = cls_res.json()["class_id"]
        created_class_ids.append(class_id)

        assert client.post("/api/classes", headers=s1_hdr, json={"class_name": "X", "section": "A", "academic_year": "2026-2027"}).status_code == 403
        assert client.post("/api/enrollments", headers=s1_hdr, json={"class_id": class_id}).status_code == 201

        roster = client.get(f"/api/classes/{class_id}/students", headers=t_hdr)
        assert roster.status_code == 200 and len(roster.json()) == 1
        assert client.get(f"/api/classes/{class_id}/students", headers=s1_hdr).status_code == 403

        # 6. S3 Presigned URLs + Lecture AI Pipeline (mocking S3 download bytes while calling REAL Groq LLM extraction!)
        presign_lec = client.post("/api/storage/lecture-upload-url", headers=t_hdr, json={"class_id": class_id, "filename": "dbms_lec1.wav", "content_type": "audio/wav"})
        assert presign_lec.status_code == 200 and "upload_url" in presign_lec.json()
        s3_key = presign_lec.json()["s3_key"]

        fake_transcript = (
            "Today we covered Database Normalization, First Normal Form, Second Normal Form, and Third Normal Form. "
            "For your assignment, please design a normalized ER diagram and relational schema up to 3NF for a library system. "
            "Submit it by December 25, 2026."
        )
        with patch("app.services.lecture_pipeline.transcribe_s3_audio", return_value=fake_transcript):
            lec_res = client.post(
                "/api/lectures",
                headers=t_hdr,
                json={
                    "class_id": class_id,
                    "lecture_title": "Database Normalization",
                    "lecture_date": "2026-12-16",
                    "s3_key": s3_key,
                },
            )
        assert lec_res.status_code == 201, lec_res.text
        lec_data = lec_res.json()
        lecture_id = lec_data["lecture"]["lecture_id"]
        created_lecture_ids.append(lecture_id)
        assert lec_data["lecture"]["transcript"] == fake_transcript
        assert lec_data["summary"] and len(lec_data["summary"]["summary"]) > 10
        assert lec_data["assignment"] is not None, "Expected AI assignment extraction"
        extracted_aid = lec_data["assignment"]["assignment_id"]
        created_assignment_ids.append(extracted_aid)

        # Enrolled student can read lecture summary; unenrolled student2 cannot!
        assert client.get(f"/api/lectures/{lecture_id}", headers=s1_hdr).status_code == 200
        assert client.get(f"/api/lectures/{lecture_id}", headers=s2_hdr).status_code == 403

        # 7. Quiz Generation (real Groq LLM!), Review/Publish, Attempt, Score, Duplicate Prevention
        gen_res = client.post("/api/quizzes/generate", headers=t_hdr, json={"lecture_id": lecture_id})
        assert gen_res.status_code == 200, gen_res.text
        draft_quiz = gen_res.json()
        assert len(draft_quiz["questions"]) >= 1

        pub_res = client.post("/api/quizzes", headers=t_hdr, json=draft_quiz)
        assert pub_res.status_code == 201, pub_res.text
        quiz_id = pub_res.json()["quiz_id"]
        created_quiz_ids.append(quiz_id)

        # Student2 (not enrolled) cannot view or attempt quiz
        assert client.get(f"/api/quizzes/{quiz_id}", headers=s2_hdr).status_code == 403

        # Student1 views quiz (answers stripped!) & submits answers
        s_quiz = client.get(f"/api/quizzes/{quiz_id}", headers=s1_hdr).json()
        assert "correct_answer" not in s_quiz["questions"][0]

        answers = [q["correct_answer"] for q in draft_quiz["questions"]]
        att_res = client.post(f"/api/quizzes/{quiz_id}/attempt", headers=s1_hdr, json={"answers": answers})
        assert att_res.status_code == 200 and att_res.json()["score"] == 100.0, att_res.text
        # Duplicate attempt blocked
        assert client.post(f"/api/quizzes/{quiz_id}/attempt", headers=s1_hdr, json={"answers": answers}).status_code == 409

        # 8. Manual Assignments: Upcoming Reminder & Overdue Parent Notification + Submission
        upcoming_due = (datetime.now(timezone.utc) + timedelta(hours=12)).isoformat()
        overdue_due = (datetime.now(timezone.utc) - timedelta(hours=6)).isoformat()

        up_res = client.post("/api/assignments", headers=t_hdr, json={"class_id": class_id, "title": "Upcoming HW", "description": "Read ch 3", "due_date": upcoming_due})
        od_res = client.post("/api/assignments", headers=t_hdr, json={"class_id": class_id, "title": "Overdue DBMS HW", "description": "Submit SQL queries", "due_date": overdue_due})
        assert up_res.status_code == 201 and od_res.status_code == 201
        up_aid = up_res.json()["assignment_id"]
        od_aid = od_res.json()["assignment_id"]
        created_assignment_ids.extend([up_aid, od_aid])

        # Trigger reminder & overdue detection
        notif_summary = process_deadline_reminders_and_overdue(supabase_db)
        assert notif_summary["reminders_sent"] >= 1, notif_summary
        assert notif_summary["student_overdue_sent"] >= 1, notif_summary
        assert notif_summary["parent_alerts_sent"] >= 1, notif_summary
        assert notif_summary["ivr_logged"] >= 1, notif_summary

        # Deduplication check: running again should send 0 duplicates
        notif_summary_2 = process_deadline_reminders_and_overdue(supabase_db)
        assert notif_summary_2["parent_alerts_sent"] == 0

        # Check parent notifications & mark read
        p_notifs = client.get("/api/notifications", headers=p_hdr).json()
        assert p_notifs["unread_count"] >= 1
        nid = p_notifs["notifications"][0]["notification_id"]
        assert client.patch(f"/api/notifications/{nid}/read", headers=p_hdr).status_code == 200

        # Student submits assignment via presigned S3 key & teacher evaluates
        presign_sub = client.post("/api/storage/submission-upload-url", headers=s1_hdr, json={"assignment_id": up_aid, "filename": "hw.pdf", "content_type": "application/pdf"})
        assert presign_sub.status_code == 200
        sub_key = presign_sub.json()["s3_key"]

        sub_res = client.post(f"/api/assignments/{up_aid}/submit", headers=s1_hdr, json={"submission_url": sub_key})
        assert sub_res.status_code == 200, sub_res.text
        submission_id = sub_res.json()["submission_id"]

        eval_res = client.patch(f"/api/assignments/submissions/{submission_id}", headers=t_hdr, json={"status": "graded"})
        assert eval_res.status_code == 200 and eval_res.json()["status"] == "graded"

        # 9. Attendance marking & stats
        att_mark = client.post("/api/attendance/mark", headers=t_hdr, json={"class_id": class_id, "attendance_date": "2026-12-16", "records": [{"student_id": s1_id, "status": "present"}]})
        assert att_mark.status_code == 200
        assert client.get(f"/api/attendance/class/{class_id}", headers=t_hdr).json()["class_stats"]["attendance_percentage"] == 100.0
        assert client.get("/api/attendance/me", headers=s1_hdr).json()["overall_percentage"] == 100.0

        # 10. Student Dashboard & Parent Dashboard + Cross-student isolation
        s_dash = client.get("/api/students/dashboard", headers=s1_hdr)
        assert s_dash.status_code == 200
        assert s_dash.json()["academic_performance"]["attendance_percentage"] == 100.0

        p_dash = client.get(f"/api/parents/children/{s1_id}/dashboard", headers=p_hdr)
        assert p_dash.status_code == 200
        assert p_dash.json()["assignments"]["counts"]["overdue"] >= 1
        assert len(p_dash.json()["ivr_alerts"]) >= 1

        # Parent cannot access unlinked Student2!
        assert client.get(f"/api/parents/children/{s2_id}/dashboard", headers=p_hdr).status_code == 403

        print("ALL 17 E2E WORKFLOW VERIFICATIONS PASSED SUCCESSFULLY!")

    finally:
        # Clean up test records cleanly in dependency order
        for uid in created_user_ids:
            supabase_db.table("notifications").delete().eq("user_id", uid).execute()
        if created_quiz_ids:
            supabase_db.table("quiz_attempts").delete().in_("quiz_id", created_quiz_ids).execute()
            supabase_db.table("quizzes").delete().in_("quiz_id", created_quiz_ids).execute()
        if created_assignment_ids:
            supabase_db.table("ivr_calls").delete().in_("assignment_id", created_assignment_ids).execute()
            supabase_db.table("submissions").delete().in_("assignment_id", created_assignment_ids).execute()
            supabase_db.table("assignments").delete().in_("assignment_id", created_assignment_ids).execute()
        if created_lecture_ids:
            supabase_db.table("lecture_summaries").delete().in_("lecture_id", created_lecture_ids).execute()
            supabase_db.table("lectures").delete().in_("lecture_id", created_lecture_ids).execute()
        if created_class_ids:
            supabase_db.table("attendance").delete().in_("class_id", created_class_ids).execute()
            supabase_db.table("enrollments").delete().in_("class_id", created_class_ids).execute()
            supabase_db.table("classes").delete().in_("class_id", created_class_ids).execute()
        for uid in created_user_ids:
            supabase_db.table("users").delete().eq("user_id", uid).execute()
            try:
                supabase_admin.auth.admin.delete_user(uid)
            except Exception:
                pass


if __name__ == "__main__":
    run_e2e_tests()
