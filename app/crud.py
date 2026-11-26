from sqlalchemy import or_
from sqlalchemy.orm import Session

from app import auth, models, schemas


def get_user_by_username(db: Session, username: str):
    return db.query(models.User).filter(models.User.username == username).first()


def create_user(db: Session, user: schemas.UserCreate):
    db_user = models.User(
        username=user.username,
        hashed_password=auth.hash_password(user.password),
    )
    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    return db_user


def create_task(db: Session, task: schemas.TaskCreate, owner_id: int):
    values = task.model_dump()
    if values.get("assignee_id") is None:
        values["assignee_id"] = owner_id
    db_task = models.Task(**values, owner_id=owner_id)
    db.add(db_task)
    db.commit()
    db.refresh(db_task)
    return db_task


def get_tasks(
    db: Session,
    owner_id: int,
    status: str | None = None,
    topic: str | None = None,
    search: str | None = None,
    assignee_id: int | None = None,
    skip: int = 0,
    limit: int = 100,
):
    query = db.query(models.Task).filter(models.Task.owner_id == owner_id)

    if status:
        query = query.filter(models.Task.status == status)
    if topic:
        query = query.filter(models.Task.topic == topic)
    if assignee_id is not None:
        query = query.filter(models.Task.assignee_id == assignee_id)
    if search:
        pattern = f"%{search}%"
        query = query.filter(
            or_(
                models.Task.title.ilike(pattern),
                models.Task.description.ilike(pattern),
            )
        )

    return (
        query.order_by(models.Task.created_at.desc(), models.Task.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


def get_task(db: Session, task_id: int, owner_id: int):
    return (
        db.query(models.Task)
        .filter(
            models.Task.id == task_id,
            models.Task.owner_id == owner_id,
        )
        .first()
    )


def update_task(db: Session, task_id: int, owner_id: int, changes: dict):
    task = get_task(db, task_id, owner_id)
    if task is None:
        return None

    for field, value in changes.items():
        setattr(task, field, value)

    db.commit()
    db.refresh(task)
    return task


def update_task_status(db: Session, task_id: int, status: str, owner_id: int):
    return update_task(db, task_id, owner_id, {"status": status})


def delete_task(db: Session, task_id: int, owner_id: int):
    task = get_task(db, task_id, owner_id)
    if task is not None:
        db.delete(task)
        db.commit()
    return task

