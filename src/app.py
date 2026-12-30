"""
High School Management System API

A super simple FastAPI application that allows students to view and sign up
for extracurricular activities at Mergington High School.
"""

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from storage import (
    ActivityNotFound,
    ActivityStore,
    AlreadyRegistered,
    NotRegistered,
    PersistenceError,
)

current_dir = Path(__file__).parent
database_path = Path(
    os.environ.get("ACTIVITIES_DB_PATH", current_dir / "activities.sqlite3")
)
store = ActivityStore(database_path, current_dir / "activities.json")
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        store.initialize()
    except (PersistenceError, RuntimeError):
        logger.exception("Activity storage initialization failed")
        raise
    yield


app = FastAPI(
    title="Mergington High School API",
    description="API for viewing and signing up for extracurricular activities",
    lifespan=lifespan,
)

app.mount(
    "/static",
    StaticFiles(directory=os.path.join(Path(__file__).parent, "static")),
    name="static",
)


@app.get("/")
def root():
    return RedirectResponse(url="/static/index.html")


@app.get("/activities")
def get_activities():
    try:
        return store.get_activities()
    except PersistenceError as exc:
        logger.exception("Unable to read activities")
        raise HTTPException(
            status_code=503, detail="Activity storage is unavailable"
        ) from exc


@app.post("/activities/{activity_name}/signup")
def signup_for_activity(activity_name: str, email: str):
    """Sign up a student for an activity"""
    try:
        store.register(activity_name, email)
    except ActivityNotFound as exc:
        raise HTTPException(status_code=404, detail="Activity not found") from exc
    except AlreadyRegistered as exc:
        raise HTTPException(
            status_code=400, detail="Student is already signed up"
        ) from exc
    except PersistenceError as exc:
        logger.exception("Unable to save activity registration")
        raise HTTPException(
            status_code=503,
            detail="Activity registration could not be saved",
        ) from exc
    return {"message": f"Signed up {email} for {activity_name}"}


@app.delete("/activities/{activity_name}/unregister")
def unregister_from_activity(activity_name: str, email: str):
    """Unregister a student from an activity"""
    try:
        store.unregister(activity_name, email)
    except ActivityNotFound as exc:
        raise HTTPException(status_code=404, detail="Activity not found") from exc
    except NotRegistered as exc:
        raise HTTPException(
            status_code=400,
            detail="Student is not signed up for this activity",
        ) from exc
    except PersistenceError as exc:
        logger.exception("Unable to save activity unregistration")
        raise HTTPException(
            status_code=503,
            detail="Activity unregistration could not be saved",
        ) from exc
    return {"message": f"Unregistered {email} from {activity_name}"}
