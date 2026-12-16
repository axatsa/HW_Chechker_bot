import pytest
from aiogram.fsm.storage.base import StorageKey

from storage.db import Database
from storage.fsm_sqlite import SQLiteStorage


@pytest.mark.asyncio
async def test_fsm_state_and_data_survive_storage_recreation(tmp_path):
    db_path = str(tmp_path / "bot.db")
    db = Database(db_path)
    await db.init()
    storage = SQLiteStorage(db)
    key = StorageKey(bot_id=1, chat_id=2, user_id=3)

    await storage.set_state(key, "UserStates:active")
    await storage.set_data(key, {"subject": "math", "type": "math"})
    await storage.close()

    db2 = Database(db_path)
    await db2.init()
    storage2 = SQLiteStorage(db2)
    assert await storage2.get_state(key) == "UserStates:active"
    assert await storage2.get_data(key) == {"subject": "math", "type": "math"}
    await storage2.close()


@pytest.mark.asyncio
async def test_users_and_request_log(tmp_path):
    db = Database(str(tmp_path / "bot.db"))
    await db.init()
    await db.upsert_user(10, "student", "Student")
    await db.log_request(10, "math", "math", True, True, model_name="gemini-test", duration_ms=12)
    async with db._require_conn().execute("SELECT * FROM requests_log") as cursor:
        row = await cursor.fetchone()
    assert row["user_id"] == 10
    assert row["model_name"] == "gemini-test"
    assert row["duration_ms"] == 12
    await db.save_context(10, "math", "math", "x²=4", "x=±2")
    context = await db.get_context(10)
    assert context["question"] == "x²=4"
    assert context["answer"] == "x=±2"
    await db.close()
