import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.assignments import router as assignments_router
from app.attendance import router as attendance_router
from app.auth import router as auth_router
from app.classes import router as classes_router
from app.enrollments import router as enrollments_router
from app.lectures import router as lectures_router
from app.notifications import router as notifications_router
from app.parents import router as parents_router
from app.quizzes import router as quizzes_router
from app.services.notification_scheduler import notification_background_loop
from app.storage import router as storage_router
from app.students import router as students_router


@asynccontextmanager
async def lifespan(_app: FastAPI):
    task = asyncio.create_task(notification_background_loop())
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(title="AI Smart Classroom API", lifespan=lifespan)

# Allow frontend HTML/JS to call the FastAPI backend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router.router)
app.include_router(classes_router.router)
app.include_router(enrollments_router.router)
app.include_router(lectures_router.router)
app.include_router(storage_router.router)
app.include_router(assignments_router.router)
app.include_router(attendance_router.router)
app.include_router(quizzes_router.router)
app.include_router(students_router.router)
app.include_router(parents_router.router)
app.include_router(notifications_router.router)


@app.get("/health")
def health_check():
    return {"status": "ok"}


frontend_dir = Path(__file__).resolve().parents[2] / "Frontend"
if frontend_dir.is_dir():
    app.mount("/", StaticFiles(directory=str(frontend_dir), html=True), name="frontend")
