from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import CurrentUser, Db, check_origin
from app.schemas.analytics import ActivityRecorded, ActivityReport, Dashboard, PerformanceView, SubjectsView, TopicList
from app.services import analytics, study_activity

router = APIRouter(tags=["Learning analytics"], dependencies=[Depends(check_origin)])
Timezone = Annotated[str, Query(min_length=1, max_length=80)]
TopicStatus = Literal["insufficient", "weak", "developing", "strong"]


@router.get("/api/analytics/dashboard")
def dashboard(db: Db, user: CurrentUser, timezone: Timezone = "UTC") -> Dashboard:
    return analytics.dashboard(db, user.id, study_activity.get_zone(timezone), study_activity.utc_now())


@router.get("/api/analytics/performance")
def performance(db: Db, user: CurrentUser, days: Annotated[int, Query(ge=7, le=90)] = 30,
                timezone: Timezone = "UTC") -> PerformanceView:
    return analytics.performance(db, user.id, study_activity.get_zone(timezone), days, study_activity.utc_now())


@router.get("/api/analytics/subjects")
def subjects(db: Db, user: CurrentUser) -> SubjectsView:
    return analytics.subjects_view(db, user.id)


@router.get("/api/learning/progress")
def progress(db: Db, user: CurrentUser, page: Annotated[int, Query(ge=1, le=2000)] = 1,
             per_page: Annotated[int, Query(ge=1, le=50)] = 12, status: TopicStatus | None = None) -> TopicList:
    return analytics.topics_view(db, user.id, page, per_page, status)


@router.get("/api/learning/weak-topics")
def weaknesses(db: Db, user: CurrentUser, page: Annotated[int, Query(ge=1, le=2000)] = 1,
               per_page: Annotated[int, Query(ge=1, le=50)] = 12) -> TopicList:
    return analytics.topics_view(db, user.id, page, per_page, "weak")


@router.post("/api/learning/activity")
def report(body: ActivityReport, db: Db, user: CurrentUser) -> ActivityRecorded:
    return ActivityRecorded(accepted=study_activity.report(db, user.id, body, study_activity.utc_now()))
