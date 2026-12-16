from typing import Any, Dict, Mapping, Optional

from aiogram.fsm.state import State
from aiogram.fsm.storage.base import BaseStorage, StateType, StorageKey

from storage.db import Database


def build_storage_key(key: StorageKey) -> str:
    return (
        f"{key.bot_id}:{key.chat_id}:{key.user_id}:"
        f"{key.thread_id or ''}:{key.business_connection_id or ''}:{key.destiny}"
    )


class SQLiteStorage(BaseStorage):
    """Персистентное хранилище FSM-состояний на базе SQLite."""

    def __init__(self, db: Database):
        self.db = db

    async def set_state(self, key: StorageKey, state: StateType = None) -> None:
        state_str = state.state if isinstance(state, State) else state
        await self.db.set_fsm_state(build_storage_key(key), state_str)

    async def get_state(self, key: StorageKey) -> Optional[str]:
        return await self.db.get_fsm_state(build_storage_key(key))

    async def set_data(self, key: StorageKey, data: Mapping[str, Any]) -> None:
        await self.db.set_fsm_data(build_storage_key(key), dict(data))

    async def get_data(self, key: StorageKey) -> Dict[str, Any]:
        return await self.db.get_fsm_data(build_storage_key(key))

    async def close(self) -> None:
        await self.db.close()
