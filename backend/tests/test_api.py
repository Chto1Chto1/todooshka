import asyncio
from datetime import timedelta

from sqlalchemy import func, select

from app.config import today
from app.models import ActivityLog, Task, User

from .conftest import init_data


async def add_subject(c, name="Базы данных"):
    r = await c.post("/api/subjects", json={"name": name})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def add_task(c, subject_id, title="Лаба", **extra):
    r = await c.post("/api/tasks", json={"subject_id": subject_id, "title": title, **extra})
    assert r.status_code == 201, r.text
    return r.json()


async def test_rejects_unsigned_forged_and_old_requests(client):
    c = client()
    good = init_data(1)
    for bad in ("", "garbage", good.replace("hash=", "hash=0"), init_data(1, token="1:other"),
                init_data(1, age=90000)):
        r = await c.get("/api/tasks", headers={"X-Telegram-Init-Data": bad})
        assert r.status_code == 401, bad
    assert (await c.get("/api/tasks")).status_code == 200


async def test_subject_rules(client):
    c = client()
    sid = await add_subject(c, "базы данных")
    for name in ("", "   ", "x" * 65, "Базы  Данных"):
        assert (await c.post("/api/subjects", json={"name": name})).status_code == 400, name
    r = await c.patch(f"/api/subjects/{sid}", json={"name": "Химия"})
    assert r.json()["name"] == "Химия"
    await add_subject(c, "Базы данных")  # старое название снова свободно
    assert (await c.patch(f"/api/subjects/{sid}", json={"name": "БАЗЫ ДАННЫХ"})).status_code == 400
    assert [s["name"] for s in (await c.get("/api/subjects")).json()] == ["Базы данных", "Химия"]


async def test_task_lifecycle(client, db):
    c = client()
    sid = await add_subject(c)
    late = await add_task(c, sid, "Позже", due_date=str(today() + timedelta(days=5)))
    none = await add_task(c, sid, "Без срока")
    soon = await add_task(c, sid, "Скоро", due_date=str(today()), description="текст")
    ids = [t["id"] for t in (await c.get("/api/tasks")).json()]
    assert ids == [soon["id"], late["id"], none["id"]]
    assert soon["status"] == "new"

    r = await c.patch(f"/api/tasks/{soon['id']}", json={"status": "done"})
    assert r.json()["status"] == "done"
    assert (await db.get(Task, soon["id"])).completed_at is not None
    assert len((await c.get("/api/tasks")).json()) == 2
    assert [t["id"] for t in (await c.get("/api/tasks?scope=done")).json()] == [soon["id"]]
    assert (await c.get("/api/subjects")).json()[0]["active_tasks"] == 2

    await c.patch(f"/api/tasks/{soon['id']}", json={"status": "in_progress"})
    db.expire_all()
    assert (await db.get(Task, soon["id"])).completed_at is None

    r = await c.patch(f"/api/tasks/{late['id']}", json={"due_date": None, "title": "Новое"})
    assert (r.json()["due_date"], r.json()["title"]) == (None, "Новое")
    assert (await c.delete(f"/api/tasks/{none['id']}")).status_code == 204
    assert (await c.delete(f"/api/tasks/{none['id']}")).status_code == 404


async def test_task_validation(client):
    c = client()
    sid = await add_subject(c)
    yesterday = str(today() - timedelta(days=1))
    for bad in ({"title": " "}, {"title": "x" * 201}, {"title": "a", "due_date": yesterday}):
        r = await c.post("/api/tasks", json={"subject_id": sid, **bad})
        assert r.status_code == 400
    assert (await c.get("/api/tasks")).json() == []


async def test_users_are_isolated(client):
    a, b = client(1), client(2, name="Борис")
    sid = await add_subject(a)
    task = await add_task(a, sid)
    b_sid = await add_subject(b)
    assert (await b.get("/api/tasks?scope=all")).json() == []
    assert (await b.get(f"/api/tasks?subject_id={sid}")).json() == []
    for r in (
        await b.patch(f"/api/tasks/{task['id']}", json={"status": "done"}),
        await b.delete(f"/api/tasks/{task['id']}"),
        await b.patch(f"/api/subjects/{sid}", json={"name": "Взлом"}),
        await b.delete(f"/api/subjects/{sid}"),
        await b.post("/api/tasks", json={"subject_id": sid, "title": "Чужая"}),
        await a.patch(f"/api/tasks/{task['id']}", json={"subject_id": b_sid}),
    ):
        assert r.status_code == 404
    assert (await a.get("/api/tasks")).json() == [task]


async def test_deleting_subject_deletes_its_tasks(client, db):
    c = client()
    sid = await add_subject(c)
    await add_task(c, sid)
    assert (await c.delete(f"/api/subjects/{sid}")).status_code == 204
    assert await db.scalar(select(func.count()).select_from(Task)) == 0


async def test_parallel_first_requests_create_one_user(client, db):
    c = client(77)
    results = await asyncio.gather(*(c.get("/api/subjects") for _ in range(5)))
    assert {r.status_code for r in results} == {200}
    assert await db.scalar(
        select(func.count()).select_from(User).where(User.telegram_id == 77)) == 1


async def test_activity_is_logged(client, db):
    c = client()
    task = await add_task(c, await add_subject(c))
    await c.patch(f"/api/tasks/{task['id']}", json={"status": "done"})
    await c.delete(f"/api/tasks/{task['id']}")
    events = list(await db.scalars(select(ActivityLog.event_type).order_by(ActivityLog.event_id)))
    assert events == ["subject_added", "task_created", "status_changed", "task_deleted"]


async def test_frontend_and_health(client):
    c = client()
    assert "ToDooshka" in (await c.get("/")).text
    assert (await c.get("/app.js")).status_code == 200
    assert (await c.get("/health")).json() == {"status": "ok"}
