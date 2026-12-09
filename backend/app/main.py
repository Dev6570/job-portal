from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.admin.router import router as admin_router
from app.applications.router import router as applications_router
from app.assessments.router import router as assessments_router
from app.resume.router import router as resume_router
from app.analytics.router import router as analytics_router
from app.audit import AuditLogMiddleware
from app.auth.router import router as auth_router
from app.config import settings
from app.drives.router import router as drives_router
from app.interviews.router import router as interviews_router
from app.notifications.router import router as notifications_router
from app.students.router import router as students_router
from app.jobs.archival import start_scheduler, stop_scheduler


@asynccontextmanager
async def lifespan(app: FastAPI):
    start_scheduler()
    yield
    stop_scheduler()


app = FastAPI(title="Job & Internship Management Portal API", lifespan=lifespan)

# Allowed browser origins come from the CORS_ORIGINS setting (comma-separated,
# validated at startup). It defaults to the local Vite dev server only; set it
# to the deployed frontend origin(s) in production.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_middleware(AuditLogMiddleware)

app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(drives_router)
app.include_router(students_router)
app.include_router(applications_router)
app.include_router(interviews_router)
app.include_router(notifications_router)
app.include_router(assessments_router)
app.include_router(resume_router)
app.include_router(analytics_router)


@app.get("/health")
def health():
    return {"status": "ok"}
