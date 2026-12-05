from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any

from aiogram.exceptions import DataNotDictLikeError
from aiogram.fsm.state import State
from aiogram.fsm.storage.base import BaseStorage, StateType, StorageKey
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models import FsmRecord


class SQLAlchemyFSMStorage(BaseStorage):
    """Persistent aiogram FSM storage backed by SQLite or PostgreSQL.

    Event-level mutual exclusion is provided separately by aiogram's event
    isolation. The database is the source of truth for FSM state and payload.
    """

    def __init__(
        self,
        sessions: async_sessionmaker,
        *,
        max_data_bytes: int = 65_536,
    ) -> None:
        self._sessions = sessions
        self._max_data_bytes = max_data_bytes
        self._dialect = sessions.kw.get("bind").dialect.name
        if self._dialect not in {"sqlite", "postgresql"}:
            raise ValueError("Persistent FSM supports SQLite and PostgreSQL only")

    @staticmethod
    def _key_payload(key: StorageKey) -> dict[str, object]:
        return {
            "bot_id": key.bot_id,
            "chat_id": key.chat_id,
            "user_id": key.user_id,
            "thread_id": key.thread_id,
            "business_connection_id": key.business_connection_id,
            "destiny": key.destiny,
            "is_guest": key.is_guest,
        }

    @classmethod
    def _key_hash(cls, key: StorageKey) -> tuple[str, dict[str, object]]:
        payload = cls._key_payload(key)
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest(), payload

    def _encode_data(self, data: Mapping[str, Any]) -> dict[str, Any]:
        if not isinstance(data, Mapping):
            raise DataNotDictLikeError(
                f"FSM data must be a mapping, got {type(data).__name__}"
            )
        try:
            encoded = json.dumps(
                dict(data),
                ensure_ascii=False,
                allow_nan=False,
                separators=(",", ":"),
            )
        except (TypeError, ValueError) as exc:
            raise ValueError("FSM data must contain JSON-serializable values only") from exc
        if len(encoded.encode("utf-8")) > self._max_data_bytes:
            raise ValueError(
                f"FSM data exceeds the configured {self._max_data_bytes}-byte limit"
            )
        return json.loads(encoded)

    async def _upsert(self, key: StorageKey, **changes: Any) -> None:
        key_hash, payload = self._key_hash(key)
        now = datetime.now(timezone.utc)
        insert_values: dict[str, Any] = {
            "key_hash": key_hash,
            "key_payload": payload,
            "state": None,
            "data": {},
            "updated_at": now,
        }
        insert_values.update(changes)

        async with self._sessions.begin() as session:
            if self._dialect == "sqlite":
                statement = sqlite_insert(FsmRecord).values(**insert_values)
            else:
                statement = postgres_insert(FsmRecord).values(**insert_values)
            update_values = {name: getattr(statement.excluded, name) for name in changes}
            update_values["updated_at"] = now
            statement = statement.on_conflict_do_update(
                index_elements=[FsmRecord.key_hash],
                set_=update_values,
            )
            await session.execute(statement)

    async def set_state(self, key: StorageKey, state: StateType = None) -> None:
        value = state.state if isinstance(state, State) else state
        if value is not None and not isinstance(value, str):
            raise TypeError("FSM state must be a string, State instance, or None")
        await self._upsert(key, state=value)

    async def get_state(self, key: StorageKey) -> str | None:
        key_hash, _ = self._key_hash(key)
        async with self._sessions() as session:
            record = await session.get(FsmRecord, key_hash)
            return record.state if record else None

    async def set_data(self, key: StorageKey, data: Mapping[str, Any]) -> None:
        await self._upsert(key, data=self._encode_data(data))

    async def get_data(self, key: StorageKey) -> dict[str, Any]:
        key_hash, _ = self._key_hash(key)
        async with self._sessions() as session:
            record = await session.get(FsmRecord, key_hash)
            if record is None:
                return {}
            return json.loads(json.dumps(record.data, ensure_ascii=False))

    async def close(self) -> None:
        # The Database object owns the shared engine and closes it after polling.
        return None
