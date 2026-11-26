from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


TaskStatus = Literal["new", "in_progress", "done"]


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=50, pattern=r"^[a-zA-Z0-9_.-]+$")
    password: str = Field(min_length=8, max_length=72)

    @field_validator("password")
    @classmethod
    def password_must_fit_bcrypt(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Пароль не должен превышать 72 байта")
        return value


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = None
    topic: str | None = Field(default=None, max_length=100)
    status: TaskStatus = "new"
    assignee_id: int | None = None


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    topic: str | None = Field(default=None, max_length=100)
    status: TaskStatus | None = None
    assignee_id: int | None = None


class TaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str | None
    topic: str | None
    status: TaskStatus
    owner_id: int
    assignee_id: int | None
    assignee_username: str | None
    created_at: datetime
    updated_at: datetime


class StatusCount(BaseModel):
    status: str
    count: int


class TopicCount(BaseModel):
    topic: str
    count: int


class AssigneeCount(BaseModel):
    username: str
    count: int


class AnalyticsResponse(BaseModel):
    total: int
    by_status: list[StatusCount]
    by_topic: list[TopicCount]
    by_assignee: list[AssigneeCount]
