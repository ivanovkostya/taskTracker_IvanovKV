from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from sqlalchemy.orm import Session

from app import models
from app.database import SessionLocal


STATUS_LABELS = {
    "new": "Новая",
    "in_progress": "В работе",
    "done": "Сделана",
}


def _tasks_dataframe(tasks) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "status": task.status,
                "topic": task.topic or "Без темы",
                "assignee": task.assignee.username if task.assignee else "Не назначен",
            }
            for task in tasks
        ],
        columns=["status", "topic", "assignee"],
    )


def build_user_analytics(db: Session, owner_id: int) -> dict:
    tasks = (
        db.query(models.Task)
        .filter(models.Task.owner_id == owner_id)
        .all()
    )
    df = _tasks_dataframe(tasks)

    if df.empty:
        return {"total": 0, "by_status": [], "by_topic": [], "by_assignee": []}

    by_status = df.groupby("status").size().sort_values(ascending=False)
    by_topic = df.groupby("topic").size().sort_values(ascending=False)
    by_assignee = df.groupby("assignee").size().sort_values(ascending=False)

    return {
        "total": int(len(df)),
        "by_status": [
            {"status": str(key), "count": int(value)}
            for key, value in by_status.items()
        ],
        "by_topic": [
            {"topic": str(key), "count": int(value)}
            for key, value in by_topic.items()
        ],
        "by_assignee": [
            {"username": str(key), "count": int(value)}
            for key, value in by_assignee.items()
        ],
    }


def build_report(output_path: str = "report.png") -> str | None:
    """Строит сводный графический отчёт по статусам, темам и исполнителям."""
    db = SessionLocal()
    try:
        tasks = db.query(models.Task).all()
        df = _tasks_dataframe(tasks)
    finally:
        db.close()

    if df.empty:
        print("Нет задач для анализа")
        return None

    status_counts = df["status"].map(lambda value: STATUS_LABELS.get(value, value)).value_counts()
    topic_counts = df["topic"].value_counts()
    assignee_counts = df["assignee"].value_counts()

    figure, axes = plt.subplots(1, 3, figsize=(15, 5))
    charts = [
        (axes[0], status_counts, "Задачи по статусам", "Статус"),
        (axes[1], topic_counts, "Задачи по темам", "Тема"),
        (axes[2], assignee_counts, "Задачи по исполнителям", "Исполнитель"),
    ]
    for axis, values, title, xlabel in charts:
        values.plot(kind="bar", ax=axis)
        axis.set_title(title)
        axis.set_xlabel(xlabel)
        axis.set_ylabel("Количество задач")
        axis.tick_params(axis="x", labelrotation=35)

    figure.tight_layout()
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(output, dpi=160, bbox_inches="tight")
    plt.close(figure)
    print(f"Отчёт сохранён: {output.resolve()}")
    return str(output)


if __name__ == "__main__":
    build_report()
