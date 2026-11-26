from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app import auth, crud, database, models, schemas
from app.analytics import build_user_analytics

app = FastAPI(
    title="Task Tracker API",
    description="Сервис управления задачами с JWT-аутентификацией и аналитикой.",
    version="1.0.0",
)

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/login")


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(database.get_db),
):
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Недействительный токен или срок его действия истёк",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, auth.SECRET_KEY, algorithms=[auth.ALGORITHM])
        username = payload.get("sub")
        if not username:
            raise credentials_error
    except JWTError:
        raise credentials_error

    user = crud.get_user_by_username(db, username)
    if user is None:
        raise credentials_error
    return user


@app.get("/", tags=["Сервис"])
def root():
    return {"message": "Task Tracker API", "docs": "/docs"}


@app.get("/health", tags=["Сервис"])
def health():
    return {"status": "ok"}


@app.post(
    "/register",
    response_model=schemas.Token,
    status_code=status.HTTP_201_CREATED,
    tags=["Аутентификация"],
)
def register(user: schemas.UserCreate, db: Session = Depends(database.get_db)):
    if crud.get_user_by_username(db, user.username):
        raise HTTPException(status_code=409, detail="Пользователь уже существует")

    created_user = crud.create_user(db, user)
    token = auth.create_token({"sub": created_user.username})
    return {"access_token": token, "token_type": "bearer"}


@app.post("/login", response_model=schemas.Token, tags=["Аутентификация"])
def login(
    form: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(database.get_db),
):
    user = crud.get_user_by_username(db, form.username)
    if user is None or not auth.verify_password(form.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Неверное имя пользователя или пароль",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = auth.create_token({"sub": user.username})
    return {"access_token": token, "token_type": "bearer"}


@app.post(
    "/tasks",
    response_model=schemas.TaskResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Задачи"],
)
def create_task(
    task: schemas.TaskCreate,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(get_current_user),
):
    if task.assignee_id is not None and db.query(models.User).filter(models.User.id == task.assignee_id).first() is None:
        raise HTTPException(status_code=404, detail="Исполнитель не найден")
    return crud.create_task(db, task, user.id)


@app.get("/tasks", response_model=list[schemas.TaskResponse], tags=["Задачи"])
def list_tasks(
    status_filter: schemas.TaskStatus | None = Query(default=None, alias="status"),
    topic: str | None = Query(default=None, max_length=100),
    search: str | None = Query(default=None, max_length=200),
    assignee_id: int | None = Query(default=None, ge=1),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    db: Session = Depends(database.get_db),
    user: models.User = Depends(get_current_user),
):
    return crud.get_tasks(
        db,
        owner_id=user.id,
        status=status_filter,
        topic=topic,
        search=search,
        assignee_id=assignee_id,
        skip=skip,
        limit=limit,
    )


@app.get(
    "/tasks/{task_id}",
    response_model=schemas.TaskResponse,
    tags=["Задачи"],
)
def get_task(
    task_id: int,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(get_current_user),
):
    task = crud.get_task(db, task_id, user.id)
    if task is None:
        raise HTTPException(status_code=404, detail="Задача не найдена")
    return task


@app.patch(
    "/tasks/{task_id}",
    response_model=schemas.TaskResponse,
    tags=["Задачи"],
)
def edit_task(
    task_id: int,
    changes: schemas.TaskUpdate,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(get_current_user),
):
    values = changes.model_dump(exclude_unset=True)
    if "title" in values and values["title"] is None:
        raise HTTPException(status_code=422, detail="Название задачи не может быть пустым")
    if "status" in values and values["status"] is None:
        raise HTTPException(status_code=422, detail="Статус задачи не может быть пустым")
    if "assignee_id" in values and values["assignee_id"] is not None:
        assignee = db.query(models.User).filter(models.User.id == values["assignee_id"]).first()
        if assignee is None:
            raise HTTPException(status_code=404, detail="Исполнитель не найден")
    if not values:
        raise HTTPException(status_code=400, detail="Не переданы поля для изменения")

    task = crud.update_task(db, task_id, user.id, values)
    if task is None:
        raise HTTPException(status_code=404, detail="Задача не найдена")
    return task


@app.patch(
    "/tasks/{task_id}/status",
    response_model=schemas.TaskResponse,
    tags=["Задачи"],
)
def change_status(
    task_id: int,
    status_value: schemas.TaskStatus = Query(alias="status"),
    db: Session = Depends(database.get_db),
    user: models.User = Depends(get_current_user),
):
    task = crud.update_task_status(db, task_id, status_value, user.id)
    if task is None:
        raise HTTPException(status_code=404, detail="Задача не найдена")
    return task


@app.delete("/tasks/{task_id}", tags=["Задачи"])
def remove_task(
    task_id: int,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(get_current_user),
):
    task = crud.delete_task(db, task_id, user.id)
    if task is None:
        raise HTTPException(status_code=404, detail="Задача не найдена")
    return {"ok": True, "deleted_task_id": task_id}


@app.get(
    "/analytics",
    response_model=schemas.AnalyticsResponse,
    tags=["Аналитика"],
)
def get_analytics(
    db: Session = Depends(database.get_db),
    user: models.User = Depends(get_current_user),
):
    return build_user_analytics(db, user.id)
