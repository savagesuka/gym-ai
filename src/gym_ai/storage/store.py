"""SQLite-адаптер под интерфейс ``services.InMemoryStore`` (U-1).

``SqliteStore`` предоставляет те же атрибуты-«коллекции» (``profiles``, ``plans``,
``logs``, …), что и in-memory store из K-2, но каждая запись сразу сохраняется в
SQLite. Благодаря этому ``GymServices(store=SqliteStore(...))`` работает без
изменений контракта, а данные переживают перезапуск приложения.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, MutableMapping, MutableSequence
from pathlib import Path
from typing import Any, Callable

from ..schemas import (
    AdaptationResult,
    BodyWeightEntry,
    WorkoutLog,
)
from .db import default_db_path, init_db
from .repository import Repository


class _ModelDict(MutableMapping[str, Any]):
    """Словарь «ключ → Pydantic-модель», читающий и пишущий в репозиторий."""

    def __init__(
        self,
        list_fn: Callable[[], list[Any]],
        get_fn: Callable[[str], Any],
        save_fn: Callable[[Any], None],
        delete_fn: Callable[[str], None],
        key_fn: Callable[[Any], str],
    ) -> None:
        self._list_fn = list_fn
        self._get_fn = get_fn
        self._save_fn = save_fn
        self._delete_fn = delete_fn
        self._key_fn = key_fn

    def __getitem__(self, key: str) -> Any:
        item = self._get_fn(str(key))
        if item is None:
            raise KeyError(key)
        return item

    def __setitem__(self, key: str, value: Any) -> None:
        self._save_fn(value)

    def __delitem__(self, key: str) -> None:
        if self._get_fn(str(key)) is None:
            raise KeyError(key)
        self._delete_fn(str(key))

    def __iter__(self) -> Iterator[str]:
        return iter([self._key_fn(item) for item in self._list_fn()])

    def __len__(self) -> int:
        return len(self._list_fn())

    def get(self, key: str, default: Any = None) -> Any:
        item = self._get_fn(str(key))
        return default if item is None else item

    def setdefault(self, key: str, default: Any = None) -> Any:
        item = self._get_fn(str(key))
        if item is not None:
            return item
        if default is None:
            return None
        self._save_fn(default)
        return default

    def keys(self) -> list[str]:  # type: ignore[override]
        return [self._key_fn(item) for item in self._list_fn()]

    def values(self) -> list[Any]:  # type: ignore[override]
        return list(self._list_fn())

    def items(self) -> list[tuple[str, Any]]:  # type: ignore[override]
        return [(self._key_fn(item), item) for item in self._list_fn()]


class _PlanOptionsDict(MutableMapping[str, list[str]]):
    def __init__(self, repo: Repository) -> None:
        self._repo = repo

    def __getitem__(self, key: str) -> list[str]:
        ids = self._repo.get_plan_options(str(key))
        if not ids:
            raise KeyError(key)
        return ids

    def __setitem__(self, key: str, value: list[str]) -> None:
        self._repo.set_plan_options(str(key), list(value))

    def __delitem__(self, key: str) -> None:
        if str(key) not in self._repo.list_plan_option_user_ids():
            raise KeyError(key)
        self._repo.delete_plan_options(str(key))

    def __iter__(self) -> Iterator[str]:
        return iter(self._repo.list_plan_option_user_ids())

    def __len__(self) -> int:
        return len(self._repo.list_plan_option_user_ids())

    def get(self, key: str, default: Any = None) -> Any:
        ids = self._repo.get_plan_options(str(key))
        return ids if ids else default


class _ActivePlansDict(MutableMapping[str, str]):
    def __init__(self, repo: Repository) -> None:
        self._repo = repo

    def __getitem__(self, key: str) -> str:
        plan_id = self._repo.get_active_plan_id(str(key))
        if plan_id is None:
            raise KeyError(key)
        return plan_id

    def __setitem__(self, key: str, value: str) -> None:
        self._repo.set_active_plan(str(key), str(value))

    def __delitem__(self, key: str) -> None:
        if self._repo.get_active_plan_id(str(key)) is None:
            raise KeyError(key)
        self._repo.delete_active_plan(str(key))

    def __iter__(self) -> Iterator[str]:
        return iter([user_id for user_id, _plan_id in self._repo.list_active_plan_entries()])

    def __len__(self) -> int:
        return len(self._repo.list_active_plan_entries())

    def get(self, key: str, default: Any = None) -> Any:
        plan_id = self._repo.get_active_plan_id(str(key))
        return default if plan_id is None else plan_id


class _WorkoutLogList(MutableSequence[WorkoutLog]):
    def __init__(self, repo: Repository) -> None:
        self._repo = repo

    def _all(self) -> list[WorkoutLog]:
        return self._repo.list_workout_logs()

    def __getitem__(self, index: int | slice) -> Any:
        return self._all()[index]

    def __setitem__(self, index: int | slice, value: Any) -> None:
        if isinstance(index, slice):
            raise TypeError("slice assignment is not supported for workout logs")
        logs = self._all()
        old = logs[index]
        self._repo.delete_workout_log(old.log_id)
        self._repo.add_workout_log(value)

    def __delitem__(self, index: int | slice) -> None:
        if isinstance(index, slice):
            raise TypeError("slice deletion is not supported for workout logs")
        old = self._all()[index]
        self._repo.delete_workout_log(old.log_id)

    def __len__(self) -> int:
        return len(self._all())

    def __iter__(self) -> Iterator[WorkoutLog]:
        return iter(self._all())

    def insert(self, index: int, value: WorkoutLog) -> None:
        self._repo.add_workout_log(value)

    def append(self, value: WorkoutLog) -> None:
        self._repo.add_workout_log(value)

    def extend(self, values: Iterable[WorkoutLog]) -> None:
        for value in values:
            self._repo.add_workout_log(value)


class _AppendProxy:
    """Объект-«список» с одной операцией ``append`` (для ``setdefault`` в сервисах)."""

    def __init__(self, append_fn: Callable[[Any], None], list_fn: Callable[[], list[Any]]) -> None:
        self._append_fn = append_fn
        self._list_fn = list_fn

    def append(self, item: Any) -> None:
        self._append_fn(item)

    def __iter__(self) -> Iterator[Any]:
        return iter(self._list_fn())

    def __len__(self) -> int:
        return len(self._list_fn())

    def __bool__(self) -> bool:
        return True


class _AdaptationMap:
    def __init__(self, repo: Repository) -> None:
        self._repo = repo

    def get(self, user_id: str, default: Any = None) -> list[AdaptationResult]:
        items = self._repo.list_adaptations(str(user_id))
        if items:
            return items
        return default if default is not None else []

    def setdefault(self, user_id: str, default: Any = None) -> _AppendProxy:
        uid = str(user_id)
        return _AppendProxy(lambda item: self._repo.add_adaptation(uid, item), lambda: self._repo.list_adaptations(uid))

    def __getitem__(self, user_id: str) -> list[AdaptationResult]:
        return self._repo.list_adaptations(str(user_id))

    def __setitem__(self, user_id: str, results: list[AdaptationResult]) -> None:
        self._repo.replace_adaptations(str(user_id), list(results))

    def __delitem__(self, user_id: str) -> None:
        self._repo.delete_adaptations(str(user_id))

    def __contains__(self, user_id: object) -> bool:
        return str(user_id) in self._repo.list_adaptation_user_ids()

    def __iter__(self) -> Iterator[str]:
        return iter(self._repo.list_adaptation_user_ids())

    def __len__(self) -> int:
        return len(self._repo.list_adaptation_user_ids())


class _ChatHistoryMap:
    def __init__(self, repo: Repository) -> None:
        self._repo = repo

    def get(self, user_id: str, default: Any = None) -> list[dict[str, Any]]:
        items = self._repo.list_chat_messages(str(user_id))
        if items:
            return items
        return default if default is not None else []

    def setdefault(self, user_id: str, default: Any = None) -> _AppendProxy:
        uid = str(user_id)
        return _AppendProxy(lambda msg: self._repo.add_chat_message(uid, msg), lambda: self._repo.list_chat_messages(uid))

    def __getitem__(self, user_id: str) -> list[dict[str, Any]]:
        return self._repo.list_chat_messages(str(user_id))

    def __setitem__(self, user_id: str, messages: list[dict[str, Any]]) -> None:
        self._repo.replace_chat_messages(str(user_id), list(messages))

    def __delitem__(self, user_id: str) -> None:
        self._repo.delete_chat_messages(str(user_id))

    def __contains__(self, user_id: object) -> bool:
        return str(user_id) in self._repo.list_chat_user_ids()

    def __iter__(self) -> Iterator[str]:
        return iter(self._repo.list_chat_user_ids())

    def __len__(self) -> int:
        return len(self._repo.list_chat_user_ids())


class _BodyWeightsMap:
    def __init__(self, repo: Repository) -> None:
        self._repo = repo

    def get(self, user_id: str, default: Any = None) -> list[BodyWeightEntry]:
        items = self._repo.list_body_weights(str(user_id))
        if items:
            return items
        return default if default is not None else []

    def setdefault(self, user_id: str, default: Any = None) -> list[BodyWeightEntry]:
        items = self._repo.list_body_weights(str(user_id))
        if items:
            return items
        return list(default or [])

    def __getitem__(self, user_id: str) -> list[BodyWeightEntry]:
        return self._repo.list_body_weights(str(user_id))

    def __setitem__(self, user_id: str, entries: list[BodyWeightEntry]) -> None:
        normalized = [
            item if isinstance(item, BodyWeightEntry) else BodyWeightEntry.model_validate(item)
            for item in entries
        ]
        self._repo.save_body_weights(str(user_id), normalized)

    def __delitem__(self, user_id: str) -> None:
        self._repo.delete_body_weights(str(user_id))

    def __contains__(self, user_id: object) -> bool:
        return str(user_id) in self._repo.list_body_weight_user_ids()

    def __iter__(self) -> Iterator[str]:
        return iter(self._repo.list_body_weight_user_ids())

    def __len__(self) -> int:
        return len(self._repo.list_body_weight_user_ids())


class SqliteStore:
    """Хранилище с интерфейсом ``InMemoryStore``, сохраняющее всё в SQLite."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else default_db_path()
        init_db(self.db_path)
        self.repo = Repository(self.db_path)

        r = self.repo
        self.profiles = _ModelDict(
            r.list_profiles, r.get_profile, r.save_profile, r.delete_profile, lambda p: p.user_id
        )
        self.plans = _ModelDict(
            lambda: r.list_plans(), r.get_plan, r.save_plan, r.delete_plan, lambda p: p.plan_id
        )
        self.plan_options = _PlanOptionsDict(r)
        self.active_plans = _ActivePlansDict(r)
        self.plan_states = _ModelDict(
            r.list_plan_states, r.get_plan_state, r.save_plan_state, r.delete_plan_state, lambda s: s.plan_id
        )
        self.logs = _WorkoutLogList(r)
        self.adaptations = _AdaptationMap(r)
        self.nutrition_plans = _ModelDict(
            r.list_nutrition_plans,
            r.get_nutrition_plan,
            r.save_nutrition_plan,
            r.delete_nutrition_plan,
            lambda n: n.user_id,
        )
        self.chat_history = _ChatHistoryMap(r)
        self.body_weights = _BodyWeightsMap(r)

    def clear_user(self, user_id: str) -> None:
        self.repo.clear_user(user_id)

    def clear_all(self) -> None:
        self.repo.clear_all()

    def version_token(self, user_id: str | None = None) -> str:
        return self.repo.version_token(user_id)

    def stats(self) -> dict[str, int]:
        return self.repo.stats()
