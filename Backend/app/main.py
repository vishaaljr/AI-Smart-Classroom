from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.auth import router as auth_router
from app.classes import router as classes_router
from app.enrollments import router as enoll_router
from app.lectures import router as lectures_router

app = FastAPI()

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
app.include_router(enoll_router.router)
app.include_router(lectures_router.router)
