from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from app.api.dependencies import CurrentUser, Db, check_origin
from app.schemas.roadmap import CreatePlan, CreateTask, Plans, PlanView, UpdatePlan, UpdateTask
from app.services import roadmap, study_activity

router = APIRouter(prefix="/api/learning/study-plans", tags=["Study roadmap"], dependencies=[Depends(check_origin)])


@router.post("", status_code=201)
def create(data: CreatePlan, db: Db, user: CurrentUser) -> PlanView:
    return roadmap.create_plan(db, user.id, data, study_activity.utc_now())


@router.get("")
def index(db: Db, user: CurrentUser, page: Annotated[int, Query(ge=1, le=2000)] = 1,
          per_page: Annotated[int, Query(ge=1, le=50)] = 12) -> Plans:
    return roadmap.list_plans(db, user.id, page, per_page)


@router.get("/{plan_id}")
def detail(plan_id: UUID, db: Db, user: CurrentUser) -> PlanView:
    return roadmap.view_plan(db, roadmap.own_plan(db, user.id, plan_id), study_activity.utc_now())


@router.patch("/{plan_id}")
def update(plan_id: UUID, data: UpdatePlan, db: Db, user: CurrentUser) -> PlanView:
    return roadmap.change_plan(db, user.id, plan_id, data, study_activity.utc_now())


@router.delete("/{plan_id}", status_code=204)
def delete(plan_id: UUID, db: Db, user: CurrentUser) -> Response:
    roadmap.remove_plan(db, user.id, plan_id)
    return Response(status_code=204)


@router.post("/{plan_id}/tasks", status_code=201)
def add_task(plan_id: UUID, data: CreateTask, db: Db, user: CurrentUser) -> PlanView:
    return roadmap.create_task(db, user.id, plan_id, data, study_activity.utc_now())


@router.patch("/{plan_id}/tasks/{task_id}")
def edit_task(plan_id: UUID, task_id: UUID, data: UpdateTask, db: Db, user: CurrentUser) -> PlanView:
    return roadmap.change_task(db, user.id, plan_id, task_id, data, study_activity.utc_now())
