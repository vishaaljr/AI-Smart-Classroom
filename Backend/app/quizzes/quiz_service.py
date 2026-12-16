from datetime import datetime, timezone
from typing import Optional
from fastapi import HTTPException, status
from supabase import Client

from app.core.dependencies import ensure_student_enrolled
from app.quizzes.schemas import QuizCreateRequest, QuizUpdateRequest
from app.services.generate_quiz import generate_mcq_quiz


def _strip_answers_for_student(questions: list[dict]) -> list[dict]:
    return [
        {
            "question": q.get("question"),
            "options": q.get("options", []),
        }
        for q in (questions or [])
    ]


def generate_quiz_draft(
    supabase: Client,
    teacher_id: str,
    lecture_id: str,
    title: Optional[str] = None,
) -> dict:
    lec_res = (
        supabase.table("lectures")
        .select("lecture_id, lecture_title, transcript, teacher_id")
        .eq("lecture_id", lecture_id)
        .eq("teacher_id", teacher_id)
        .maybe_single()
        .execute()
    )
    if not lec_res or not lec_res.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lecture not found",
        )

    lecture = lec_res.data
    summary_res = (
        supabase.table("lecture_summaries")
        .select("summary")
        .eq("lecture_id", lecture_id)
        .maybe_single()
        .execute()
    )
    summary_text = (summary_res.data or {}).get("summary") if summary_res else ""
    transcript_text = lecture.get("transcript") or ""

    if not summary_text and not transcript_text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Lecture has neither transcript nor summary to generate a quiz from",
        )

    quiz_obj = generate_mcq_quiz(
        topic=lecture["lecture_title"],
        summary=summary_text or lecture["lecture_title"],
        transcript=transcript_text,
    )
    dumped = quiz_obj.model_dump(mode="json")
    return {
        "lecture_id": lecture_id,
        "title": (title.strip() if title and title.strip() else f"{lecture['lecture_title']} Quiz"),
        "questions": dumped.get("questions", []),
    }


def publish_quiz(
    supabase: Client,
    teacher_id: str,
    payload: QuizCreateRequest,
) -> dict:
    lecture_id = str(payload.lecture_id)
    lec_res = (
        supabase.table("lectures")
        .select("lecture_id")
        .eq("lecture_id", lecture_id)
        .eq("teacher_id", teacher_id)
        .maybe_single()
        .execute()
    )
    if not lec_res or not lec_res.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lecture not found",
        )

    row = {
        "lecture_id": lecture_id,
        "teacher_id": teacher_id,
        "title": payload.title.strip(),
        "questions": [q.model_dump(mode="json") for q in payload.questions],
    }
    res = supabase.table("quizzes").insert(row).execute()
    return res.data[0]


def list_teacher_quizzes(
    supabase: Client,
    teacher_id: str,
    lecture_id: Optional[str] = None,
    class_id: Optional[str] = None,
) -> list[dict]:
    query = (
        supabase.table("quizzes")
        .select("*, lectures(lecture_title, class_id, classes(class_name, section))")
        .eq("teacher_id", teacher_id)
        .order("created_at", desc=True)
    )
    if lecture_id:
        query = query.eq("lecture_id", lecture_id)

    quizzes = query.execute().data or []
    if class_id:
        quizzes = [
            q for q in quizzes if str((q.get("lectures") or {}).get("class_id")) == class_id
        ]

    if not quizzes:
        return []

    quiz_ids = [q["quiz_id"] for q in quizzes]
    attempts_res = (
        supabase.table("quiz_attempts")
        .select("quiz_id, score")
        .in_("quiz_id", quiz_ids)
        .execute()
    )
    attempts_by_quiz: dict[str, list[float]] = {}
    for a in attempts_res.data or []:
        attempts_by_quiz.setdefault(str(a["quiz_id"]), []).append(float(a.get("score") or 0))

    results = []
    for q in quizzes:
        lec = q.pop("lectures", None) or {}
        cls = lec.get("classes") or {}
        scores = attempts_by_quiz.get(str(q["quiz_id"]), [])
        results.append(
            {
                **q,
                "lecture_title": lec.get("lecture_title"),
                "class_id": lec.get("class_id"),
                "class_name": cls.get("class_name"),
                "section": cls.get("section"),
                "question_count": len(q.get("questions") or []),
                "attempt_count": len(scores),
                "average_score": round(sum(scores) / len(scores), 2) if scores else None,
            }
        )
    return results


def list_student_quizzes(
    supabase: Client,
    student_id: str,
    class_id: Optional[str] = None,
) -> list[dict]:
    enroll_query = (
        supabase.table("enrollments")
        .select("class_id")
        .eq("student_id", student_id)
    )
    if class_id:
        enroll_query = enroll_query.eq("class_id", class_id)
    enrollments = enroll_query.execute().data or []
    class_ids = [str(e["class_id"]) for e in enrollments]
    if not class_ids:
        return []

    lectures = (
        supabase.table("lectures")
        .select("lecture_id, lecture_title, class_id, classes(class_name, section)")
        .in_("class_id", class_ids)
        .execute()
        .data
        or []
    )
    if not lectures:
        return []

    lec_by_id = {str(l["lecture_id"]): l for l in lectures}
    lecture_ids = list(lec_by_id.keys())

    quizzes = (
        supabase.table("quizzes")
        .select("*")
        .in_("lecture_id", lecture_ids)
        .order("created_at", desc=True)
        .execute()
        .data
        or []
    )
    if not quizzes:
        return []

    quiz_ids = [q["quiz_id"] for q in quizzes]
    attempts_res = (
        supabase.table("quiz_attempts")
        .select("*")
        .eq("student_id", student_id)
        .in_("quiz_id", quiz_ids)
        .execute()
    )
    attempt_by_quiz = {str(a["quiz_id"]): a for a in (attempts_res.data or [])}

    results = []
    for q in quizzes:
        qid = str(q["quiz_id"])
        lec = lec_by_id.get(str(q["lecture_id"]), {})
        cls = lec.get("classes") or {}
        attempt = attempt_by_quiz.get(qid)
        questions = q.get("questions") or []
        results.append(
            {
                "quiz_id": qid,
                "lecture_id": q["lecture_id"],
                "title": q["title"],
                "created_at": q["created_at"],
                "lecture_title": lec.get("lecture_title"),
                "class_id": lec.get("class_id"),
                "class_name": cls.get("class_name"),
                "section": cls.get("section"),
                "question_count": len(questions),
                "questions": questions if attempt else _strip_answers_for_student(questions),
                "my_attempt": attempt,
            }
        )
    return results


def get_quiz_detail(
    supabase: Client,
    quiz_id: str,
    current_user: dict,
) -> dict:
    res = (
        supabase.table("quizzes")
        .select("*, lectures(lecture_title, class_id, classes(class_name, section))")
        .eq("quiz_id", quiz_id)
        .maybe_single()
        .execute()
    )
    if not res or not res.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quiz not found")

    quiz = res.data
    lec = quiz.pop("lectures", None) or {}
    cls = lec.get("classes") or {}
    quiz["lecture_title"] = lec.get("lecture_title")
    quiz["class_id"] = lec.get("class_id")
    quiz["class_name"] = cls.get("class_name")
    quiz["section"] = cls.get("section")

    role = current_user["user"]["role"]
    profile = current_user["profile"]

    if role == "teacher":
        if str(quiz["teacher_id"]) != str(profile["teacher_id"]):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quiz not found")
        return quiz

    if role == "student":
        student_id = str(profile["student_id"])
        ensure_student_enrolled(supabase, student_id, str(lec.get("class_id")))
        attempt_res = (
            supabase.table("quiz_attempts")
            .select("*")
            .eq("quiz_id", quiz_id)
            .eq("student_id", student_id)
            .maybe_single()
            .execute()
        )
        attempt = attempt_res.data if attempt_res else None
        if not attempt:
            quiz["questions"] = _strip_answers_for_student(quiz.get("questions") or [])
        quiz["my_attempt"] = attempt
        return quiz

    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")


def update_quiz(
    supabase: Client,
    quiz_id: str,
    teacher_id: str,
    payload: QuizUpdateRequest,
) -> dict:
    updates = {}
    if payload.title is not None:
        cleaned = payload.title.strip()
        if not cleaned:
            raise HTTPException(status_code=400, detail="Title cannot be blank")
        updates["title"] = cleaned
    if payload.questions is not None:
        updates["questions"] = [q.model_dump(mode="json") for q in payload.questions]

    if not updates:
        raise HTTPException(status_code=400, detail="No fields provided to update")

    res = (
        supabase.table("quizzes")
        .update(updates)
        .eq("quiz_id", quiz_id)
        .eq("teacher_id", teacher_id)
        .execute()
    )
    if not res.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quiz not found")
    return res.data[0]


def delete_quiz(
    supabase: Client,
    quiz_id: str,
    teacher_id: str,
) -> None:
    existing = (
        supabase.table("quizzes")
        .select("quiz_id")
        .eq("quiz_id", quiz_id)
        .eq("teacher_id", teacher_id)
        .maybe_single()
        .execute()
    )
    if not existing or not existing.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quiz not found")

    supabase.table("quiz_attempts").delete().eq("quiz_id", quiz_id).execute()
    supabase.table("quizzes").delete().eq("quiz_id", quiz_id).eq("teacher_id", teacher_id).execute()


def get_quiz_attempts_for_teacher(
    supabase: Client,
    quiz_id: str,
    teacher_id: str,
) -> dict:
    q_res = (
        supabase.table("quizzes")
        .select("quiz_id, title, questions")
        .eq("quiz_id", quiz_id)
        .eq("teacher_id", teacher_id)
        .maybe_single()
        .execute()
    )
    if not q_res or not q_res.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quiz not found")

    attempts = (
        supabase.table("quiz_attempts")
        .select("*, students(student_id, roll_number, users(full_name, email))")
        .eq("quiz_id", quiz_id)
        .order("attempted_at", desc=True)
        .execute()
        .data
        or []
    )
    formatted = []
    for a in attempts:
        st = a.pop("students", None) or {}
        usr = st.get("users") or {}
        formatted.append(
            {
                **a,
                "roll_number": st.get("roll_number"),
                "full_name": usr.get("full_name"),
                "email": usr.get("email"),
            }
        )
    return {"quiz": q_res.data, "attempts": formatted}


def submit_quiz_attempt(
    supabase: Client,
    quiz_id: str,
    student_id: str,
    answers: list[str],
) -> dict:
    q_res = (
        supabase.table("quizzes")
        .select("*, lectures(class_id)")
        .eq("quiz_id", quiz_id)
        .maybe_single()
        .execute()
    )
    if not q_res or not q_res.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quiz not found")

    quiz = q_res.data
    class_id = str((quiz.get("lectures") or {}).get("class_id"))
    ensure_student_enrolled(supabase, student_id, class_id)

    existing = (
        supabase.table("quiz_attempts")
        .select("attempt_id")
        .eq("quiz_id", quiz_id)
        .eq("student_id", student_id)
        .maybe_single()
        .execute()
    )
    if existing and existing.data:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You have already attempted this quiz",
        )

    questions = quiz.get("questions") or []
    if len(answers) != len(questions):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Expected {len(questions)} answers, got {len(answers)}",
        )

    correct_count = 0
    breakdown = []
    for idx, q in enumerate(questions):
        selected = (answers[idx] or "").strip()
        correct = (q.get("correct_answer") or "").strip()
        is_correct = selected.lower() == correct.lower()
        if is_correct:
            correct_count += 1
        breakdown.append(
            {
                "question_index": idx,
                "question": q.get("question"),
                "selected_answer": selected,
                "correct_answer": correct,
                "is_correct": is_correct,
                "explanation": q.get("explanation", ""),
            }
        )

    score = round((correct_count / len(questions)) * 100.0, 2) if questions else 0.0
    res = (
        supabase.table("quiz_attempts")
        .insert(
            {
                "quiz_id": quiz_id,
                "student_id": student_id,
                "answers": answers,
                "score": score,
                "attempted_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        .execute()
    )
    attempt_row = res.data[0]
    return {
        "attempt": attempt_row,
        "score": score,
        "correct_count": correct_count,
        "total_questions": len(questions),
        "breakdown": breakdown,
    }


def list_my_quiz_attempts(supabase: Client, student_id: str) -> list[dict]:
    attempts = (
        supabase.table("quiz_attempts")
        .select("*, quizzes(title, lecture_id, lectures(lecture_title, class_id, classes(class_name, section)))")
        .eq("student_id", student_id)
        .order("attempted_at", desc=True)
        .execute()
        .data
        or []
    )
    results = []
    for a in attempts:
        q = a.pop("quizzes", None) or {}
        lec = q.get("lectures") or {}
        cls = lec.get("classes") or {}
        results.append(
            {
                **a,
                "quiz_title": q.get("title"),
                "lecture_title": lec.get("lecture_title"),
                "class_name": cls.get("class_name"),
                "section": cls.get("section"),
            }
        )
    return results
