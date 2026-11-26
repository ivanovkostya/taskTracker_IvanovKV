def register(client, username):
    return client.post(
        "/register",
        json={"username": username, "password": "strong-password-123"},
    )


def test_register_and_login(client):
    response = register(client, "alice")
    assert response.status_code == 201
    assert response.json()["token_type"] == "bearer"

    login = client.post(
        "/login",
        data={"username": "alice", "password": "strong-password-123"},
    )
    assert login.status_code == 200
    assert "access_token" in login.json()


def test_duplicate_registration(client):
    assert register(client, "alice").status_code == 201
    assert register(client, "alice").status_code == 409


def test_create_list_filter_update_delete_task(client, auth_headers):
    created = client.post(
        "/tasks",
        headers=auth_headers,
        json={
            "title": "Подготовить отчёт",
            "description": "Отчёт по проекту",
            "topic": "Учёба",
        },
    )
    assert created.status_code == 201
    task = created.json()
    task_id = task["id"]
    assert task["status"] == "new"

    filtered = client.get("/tasks?status=new&topic=Учёба", headers=auth_headers)
    assert filtered.status_code == 200
    assert len(filtered.json()) == 1

    updated = client.patch(
        f"/tasks/{task_id}",
        headers=auth_headers,
        json={"title": "Обновлённый отчёт", "status": "in_progress"},
    )
    assert updated.status_code == 200
    assert updated.json()["title"] == "Обновлённый отчёт"
    assert updated.json()["status"] == "in_progress"

    deleted = client.delete(f"/tasks/{task_id}", headers=auth_headers)
    assert deleted.status_code == 200
    assert client.get(f"/tasks/{task_id}", headers=auth_headers).status_code == 404


def test_tasks_require_authentication(client):
    assert client.get("/tasks").status_code == 401
    assert client.post("/tasks", json={"title": "No auth"}).status_code == 401


def test_user_cannot_access_another_users_task(client, auth_headers):
    created = client.post(
        "/tasks",
        headers=auth_headers,
        json={"title": "Private task"},
    )
    task_id = created.json()["id"]

    second_user = register(client, "second")
    second_token = second_user.json()["access_token"]
    second_headers = {"Authorization": f"Bearer {second_token}"}

    assert client.get(f"/tasks/{task_id}", headers=second_headers).status_code == 404
    assert client.delete(f"/tasks/{task_id}", headers=second_headers).status_code == 404


def test_analytics(client, auth_headers):
    client.post("/tasks", headers=auth_headers, json={"title": "Task 1", "topic": "Study"})
    client.post("/tasks", headers=auth_headers, json={"title": "Task 2", "topic": "Study"})
    client.post(
        "/tasks",
        headers=auth_headers,
        json={"title": "Task 3", "topic": "Work", "status": "done"},
    )

    response = client.get("/analytics", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 3
    assert {"topic": "Study", "count": 2} in data["by_topic"]
    assert {"status": "done", "count": 1} in data["by_status"]


def test_invalid_status_is_rejected(client, auth_headers):
    response = client.post(
        "/tasks",
        headers=auth_headers,
        json={"title": "Bad task", "status": "unknown"},
    )
    assert response.status_code == 422


def create_task(client, headers, **values):
    payload = {"title": "Test task", **values}
    response = client.post("/tasks", headers=headers, json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def test_task_search_is_parameterized_and_does_not_return_all(client, auth_headers):
    create_task(client, auth_headers, title="Ordinary task")
    create_task(client, auth_headers, title="Another task")

    response = client.get(
        "/tasks",
        headers=auth_headers,
        params={"search": "' OR 1=1 --"},
    )
    assert response.status_code == 200
    assert response.json() == []


def test_search_and_pagination(client, auth_headers):
    create_task(client, auth_headers, title="Alpha task", description="first")
    create_task(client, auth_headers, title="Beta task", description="needle")
    create_task(client, auth_headers, title="Gamma task", description="third")

    search = client.get("/tasks", headers=auth_headers, params={"search": "needle"})
    assert [task["title"] for task in search.json()] == ["Beta task"]

    page = client.get("/tasks", headers=auth_headers, params={"skip": 1, "limit": 1})
    assert page.status_code == 200
    assert len(page.json()) == 1
    assert page.json()[0]["title"] == "Beta task"


def test_assign_and_unassign_task(client, auth_headers):
    task = create_task(client, auth_headers)
    other_user = register(client, "assignee")
    assert other_user.status_code == 201
    # Получаем id исполнителя через отдельную задачу, созданную им.
    token = other_user.json()["access_token"]
    other_headers = {"Authorization": f"Bearer {token}"}
    other_task = create_task(client, other_headers, title="Assignee identity")
    assignee_id = other_task["owner_id"]

    assigned = client.patch(
        f"/tasks/{task['id']}", headers=auth_headers, json={"assignee_id": assignee_id}
    )
    assert assigned.status_code == 200
    assert assigned.json()["assignee_id"] == assignee_id
    assert assigned.json()["assignee_username"] == "assignee"

    unassigned = client.patch(
        f"/tasks/{task['id']}", headers=auth_headers, json={"assignee_id": None}
    )
    assert unassigned.status_code == 200
    assert unassigned.json()["assignee_id"] is None
    assert unassigned.json()["assignee_username"] is None


def test_filter_by_assignee_and_status_endpoint(client, auth_headers):
    task = create_task(client, auth_headers)
    changed = client.patch(
        f"/tasks/{task['id']}/status", headers=auth_headers, params={"status": "done"}
    )
    assert changed.status_code == 200
    assert changed.json()["status"] == "done"

    filtered = client.get(
        "/tasks", headers=auth_headers,
        params={"assignee_id": task["owner_id"], "status": "done"},
    )
    assert len(filtered.json()) == 1
    assert filtered.json()[0]["id"] == task["id"]


def test_nonexistent_assignee_is_rejected(client, auth_headers):
    response = client.post(
        "/tasks", headers=auth_headers,
        json={"title": "Invalid assignee", "assignee_id": 999999},
    )
    assert response.status_code == 404


def test_user_cannot_update_or_delete_another_users_task(client, auth_headers):
    task = create_task(client, auth_headers)
    second = register(client, "second_owner")
    second_headers = {"Authorization": f"Bearer {second.json()['access_token']}"}

    assert client.patch(
        f"/tasks/{task['id']}", headers=second_headers, json={"title": "Hacked"}
    ).status_code == 404
    assert client.patch(
        f"/tasks/{task['id']}/status", headers=second_headers, params={"status": "done"}
    ).status_code == 404
    assert client.delete(f"/tasks/{task['id']}", headers=second_headers).status_code == 404


def test_empty_analytics(client, auth_headers):
    response = client.get("/analytics", headers=auth_headers)
    assert response.status_code == 200
    assert response.json() == {
        "total": 0, "by_status": [], "by_topic": [], "by_assignee": []
    }


def test_password_longer_than_bcrypt_limit_is_rejected(client):
    response = client.post(
        "/register",
        json={"username": "longpassword", "password": "я" * 40},
    )
    assert response.status_code == 422
