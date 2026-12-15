from dataclasses import dataclass
from datetime import date, datetime, timedelta
from uuid import UUID

from sqlalchemy import case, delete, func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.documents import Document
from app.models.learning import Subject, Topic
from app.models.quizzes import Quiz
from app.models.roadmap import StudyPlan, StudyTask
from app.schemas.roadmap import CreatePlan, CreateTask, PlanSummary, Plans, PlanView, TaskView, UpdatePlan, UpdateTask
from app.services.analytics import progress_topics, weak_first
from app.services.learning_progress import name_key
from app.services.study_activity import aware, get_zone

MAX_SCHEDULE_DAYS = 120


@dataclass(frozen=True)
class Focus:
    label: str
    weak: bool = False
    quiz_id: UUID | None = None
    document_id: UUID | None = None


def own_plan(db: Session, owner_id: UUID, plan_id: UUID, lock: bool = False) -> StudyPlan:
    query = select(StudyPlan).where(StudyPlan.id == plan_id, StudyPlan.owner_id == owner_id)
    plan = db.scalar(query.with_for_update() if lock else query)
    if plan is None:
        raise AppError(404, "plan_not_found", "That study plan is unavailable.")
    return plan


def local_today(plan: StudyPlan, now: datetime) -> date:
    return now.astimezone(get_zone(plan.timezone)).date()


def schedule_dates(start: date, end: date, weekdays: list[int]) -> list[date]:
    length = (end - start).days + 1
    if not 1 <= length <= MAX_SCHEDULE_DAYS:
        raise AppError(422, "invalid_plan_dates", f"Choose a target date within the next {MAX_SCHEDULE_DAYS} days.")
    dates = [start + timedelta(days=offset) for offset in range(length)]
    study_days = [day for day in dates if day.isoweekday() in weekdays]
    if not study_days:
        raise AppError(422, "no_study_days", "Choose a study day that falls before your target date.")
    return study_days


def plan_focus(db: Session, owner_id: UUID, subject: str) -> list[Focus]:
    key = name_key(subject)
    topics = [topic for topic in progress_topics(db, owner_id) if name_key(topic.subject) == key]
    weak = weak_first(topics)
    ordered = (weak + sorted((item for item in topics if item.status != "weak"),
                             key=lambda item: (item.status == "strong", item.evidence_accuracy or 0)))[:12]
    quizzes = db.execute(select(Quiz.id, Quiz.topic_id, Quiz.topic, Quiz.document_id)
        .join(Topic, Quiz.topic_id == Topic.id).join(Subject, Topic.subject_id == Subject.id)
        .where(Quiz.owner_id == owner_id, Subject.owner_id == owner_id, Subject.name_key == key)
        .order_by(Quiz.created_at.desc(), Quiz.id).limit(50)).all()
    current_resources = {}
    for quiz_id, topic_id, title, document_id in quizzes:
        current_resources.setdefault(topic_id, (quiz_id, title, document_id))
    if ordered:
        targets = []
        for topic in ordered:
            quiz_id, _, document_id = current_resources.get(topic.id, (None, None, None))
            targets.append(Focus(topic.topic if topic.topic != "General practice" else subject,
                                 topic.status == "weak", quiz_id, document_id))
        return targets
    if quizzes:
        quiz_id, _, title, document_id = quizzes[0]
        return [Focus(title or subject, quiz_id=quiz_id, document_id=document_id)]
    document = db.scalar(select(Document.id).where(Document.owner_id == owner_id, Document.status == "ready")
                         .order_by(Document.created_at.desc(), Document.id).limit(1))
    return [Focus(subject, document_id=document)]


def add_schedule(db: Session, plan: StudyPlan, start: date, kept: list[StudyTask]) -> None:
    dates = schedule_dates(start, plan.target_date, plan.weekdays)
    focus = plan_focus(db, plan.owner_id, plan.subject)
    used: dict[date, int] = {}
    for task in kept:
        used[task.due_date] = used.get(task.due_date, 0) + task.duration_minutes
    position = max((task.position for task in kept), default=0)
    cycle = ("review", "practice", "flashcards")
    for index, day in enumerate(dates):
        remaining = plan.daily_minutes - used.get(day, 0)
        if remaining < 5:
            continue
        item = focus[index % len(focus)]
        primary = cycle[index % len(cycle)]
        if remaining >= 40:
            first_minutes = remaining // 2
            sessions = [(primary, first_minutes), (cycle[(index + 1) % len(cycle)], remaining - first_minutes)]
        else:
            sessions = [(primary, remaining)]
        for kind, minutes in sessions:
            position += 1
            verb = {"review": "Review", "practice": "Practice", "flashcards": "Recall"}[kind]
            db.add(StudyTask(
                plan_id=plan.id, position=position, title=f"{verb} {item.label}", topic_label=item.label,
                duration_minutes=minutes, due_date=day, kind=kind, priority="high" if item.weak else "normal",
                document_id=item.document_id if kind == "review" else None,
                quiz_id=item.quiz_id if kind == "practice" else None,
            ))


def view_plan(db: Session, plan: StudyPlan, now: datetime) -> PlanView:
    tasks = list(db.scalars(select(StudyTask).where(StudyTask.plan_id == plan.id)
                            .order_by(StudyTask.due_date, StudyTask.position)))
    source_ids = {task.document_id for task in tasks if task.document_id}
    available = dict(db.execute(select(Document.id, Document.source_type).where(
        Document.id.in_(source_ids), Document.owner_id == plan.owner_id, Document.status != "deleting",
    )).all()) if source_ids else {}
    views = [TaskView.model_validate(task).model_copy(update={
        "document_id": task.document_id if task.document_id in available else None,
        "source_type": available.get(task.document_id),
        "completed_at": aware(task.completed_at) if task.completed_at else None,
    }) for task in tasks]
    summary = PlanSummary.model_validate(plan).model_copy(update={
        "total_tasks": len(views), "completed_tasks": sum(task.completed_at is not None for task in views),
    })
    return PlanView(**summary.model_dump(), tasks=views, today=local_today(plan, now))


def list_plans(db: Session, owner_id: UUID, page: int, per_page: int) -> Plans:
    rows = db.execute(select(StudyPlan, func.count(StudyTask.id),
                             func.sum(case((StudyTask.completed_at.is_not(None), 1), else_=0)))
                      .outerjoin(StudyTask, StudyTask.plan_id == StudyPlan.id).where(StudyPlan.owner_id == owner_id)
                      .group_by(StudyPlan.id).order_by(StudyPlan.updated_at.desc(), StudyPlan.id)
                      .offset((page - 1) * per_page).limit(per_page + 1)).all()
    return Plans(items=[PlanSummary.model_validate(plan).model_copy(update={"total_tasks": total, "completed_tasks": done})
                        for plan, total, done in rows[:per_page]], has_more=len(rows) > per_page)


def create_plan(db: Session, owner_id: UUID, data: CreatePlan, now: datetime) -> PlanView:
    today = now.astimezone(get_zone(data.timezone)).date()
    weekdays = data.weekdays or list(range(1, 8))
    schedule_dates(today, data.target_date, weekdays)
    plan = StudyPlan(owner_id=owner_id, goal=data.goal, subject=data.subject, daily_minutes=data.daily_minutes,
                     weekdays=weekdays, timezone=data.timezone, start_date=today, target_date=data.target_date,
                     updated_at=now)
    db.add(plan)
    db.flush()
    add_schedule(db, plan, today, [])
    view = view_plan(db, plan, now)
    db.commit()
    return view


def change_plan(db: Session, owner_id: UUID, plan_id: UUID, data: UpdatePlan, now: datetime) -> PlanView:
    plan = own_plan(db, owner_id, plan_id, lock=True)
    changes = {key: value for key, value in data.model_dump(exclude_unset=True).items()
               if value is not None and value != getattr(plan, key)}
    rebuild = bool(changes.keys() - {"goal"})
    today = local_today(plan, now)
    if rebuild:
        kept = list(db.scalars(select(StudyTask).where(StudyTask.plan_id == plan.id, StudyTask.completed_at.is_not(None))))
        deadline = changes.get("target_date", plan.target_date)
        if any(task.due_date > deadline for task in kept):
            raise AppError(422, "plan_deadline_before_completed_task", "Choose a deadline after your latest completed task.")
        schedule_dates(max(today, plan.start_date), deadline, changes.get("weekdays", plan.weekdays))
        db.execute(delete(StudyTask).where(StudyTask.plan_id == plan.id, StudyTask.completed_at.is_(None)))
    for key, value in changes.items():
        setattr(plan, key, value)
    if rebuild:
        add_schedule(db, plan, max(today, plan.start_date), kept)
    if changes:
        plan.updated_at = now
    view = view_plan(db, plan, now)
    db.commit()
    return view


def validate_task_date(plan: StudyPlan, due: date) -> None:
    if not plan.start_date <= due <= plan.target_date:
        raise AppError(422, "task_outside_plan", "Choose a date within this study plan.")


def create_task(db: Session, owner_id: UUID, plan_id: UUID, data: CreateTask, now: datetime) -> PlanView:
    plan = own_plan(db, owner_id, plan_id, lock=True)
    validate_task_date(plan, data.due_date)
    position = db.scalar(select(func.coalesce(func.max(StudyTask.position), 0)).where(StudyTask.plan_id == plan.id))
    db.add(StudyTask(plan_id=plan.id, position=position + 1, kind="custom", priority="normal", **data.model_dump()))
    plan.updated_at = now
    view = view_plan(db, plan, now)
    db.commit()
    return view


def change_task(db: Session, owner_id: UUID, plan_id: UUID, task_id: UUID, data: UpdateTask, now: datetime) -> PlanView:
    plan = own_plan(db, owner_id, plan_id, lock=True)
    task = db.scalar(select(StudyTask).where(StudyTask.plan_id == plan.id, StudyTask.id == task_id))
    if task is None:
        raise AppError(404, "task_not_found", "That study task is unavailable.")
    if data.due_date is not None:
        validate_task_date(plan, data.due_date)
        task.due_date = data.due_date
    if data.title is not None:
        task.title = data.title
    if data.duration_minutes is not None:
        task.duration_minutes = data.duration_minutes
    if data.completed is not None and data.completed != (task.completed_at is not None):
        task.completed_at = now if data.completed else None
    plan.updated_at = now
    view = view_plan(db, plan, now)
    db.commit()
    return view


def remove_plan(db: Session, owner_id: UUID, plan_id: UUID) -> None:
    db.delete(own_plan(db, owner_id, plan_id, lock=True))
    db.commit()
