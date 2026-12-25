"""Репозиторий SQLite для сущностей gym-ai (U-1).

Все методы работают с Pydantic-моделями из ``gym_ai.schemas``: наружу не отдаются
«сырые» dict (кроме истории чата, которая по контракту — список сообщений).
"""

from __future__ import annotations

import json
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from ..schemas import (
    AdaptationResult,
    BodyWeightEntry,
    NutritionPlan,
    PlanState,
    UserProfile,
    WeekPlan,
    WorkoutLog,
)
from .db import connect, default_db_path, init_db

_USER_TABLES = (
    "accounts",
    "profiles",
    "plans",
    "plan_options",
    "active_plans",
    "plan_states",
    "workout_logs",
    "adaptation_results",
    "nutrition_plans",
    "chat_messages",
    "body_weights",
)


class Repository:
    """CRUD-операции Storage поверх SQLite (один файл БД, короткие транзакции)."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else default_db_path()
        init_db(self.db_path)

    @contextmanager
    def _tx(self) -> Iterator[Any]:
        conn = connect(self.db_path)
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # --- профили --------------------------------------------------------
    @staticmethod
    def _account_ids(conn: Any) -> list[str]:
        rows = conn.execute("SELECT user_id FROM accounts UNION SELECT user_id FROM profiles")
        return [row[0] for row in rows]

    def list_accounts(self) -> list[str]:
        with self._tx() as conn:
            return self._account_ids(conn)

    def create_account(self, name: str) -> str:
        user_id = name.strip()
        if not 1 <= len(user_id) <= 32 or not all(c.isalnum() or c in "_-" for c in user_id):
            raise ValueError("Введите от 1 до 32 символов — буквы, цифры, дефис или подчёркивание.")
        with self._tx() as conn:
            conn.execute("BEGIN IMMEDIATE")
            existing = {"demo", *self._account_ids(conn)}
            if user_id.casefold() in {key.casefold() for key in existing}:
                raise ValueError("Такой аккаунт уже существует.")
            conn.execute("INSERT INTO accounts(user_id) VALUES (?)", (user_id,))
        return user_id

    def save_profile(self, profile: UserProfile) -> None:
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO profiles(user_id, data, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(user_id) DO UPDATE SET data=excluded.data, updated_at=excluded.updated_at",
                (profile.user_id, profile.model_dump_json(), profile.updated_at or ""),
            )

    def get_profile(self, user_id: str) -> UserProfile | None:
        with self._tx() as conn:
            row = conn.execute("SELECT data FROM profiles WHERE user_id=?", (user_id,)).fetchone()
        return UserProfile.model_validate_json(row["data"]) if row is not None else None

    def list_profiles(self) -> list[UserProfile]:
        with self._tx() as conn:
            rows = conn.execute("SELECT data FROM profiles ORDER BY user_id").fetchall()
        return [UserProfile.model_validate_json(r["data"]) for r in rows]

    def delete_profile(self, user_id: str) -> None:
        with self._tx() as conn:
            conn.execute("DELETE FROM profiles WHERE user_id=?", (user_id,))

    # --- планы ----------------------------------------------------------
    def save_plan(self, plan: WeekPlan) -> None:
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO plans(plan_id, user_id, created_at, data) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(plan_id) DO UPDATE SET user_id=excluded.user_id, "
                "created_at=excluded.created_at, data=excluded.data",
                (plan.plan_id, plan.user_id, plan.created_at or "", plan.model_dump_json()),
            )

    def get_plan(self, plan_id: str) -> WeekPlan | None:
        with self._tx() as conn:
            row = conn.execute("SELECT data FROM plans WHERE plan_id=?", (plan_id,)).fetchone()
        return WeekPlan.model_validate_json(row["data"]) if row is not None else None

    def list_plans(self, user_id: str | None = None) -> list[WeekPlan]:
        with self._tx() as conn:
            if user_id is None:
                rows = conn.execute("SELECT data FROM plans ORDER BY created_at, plan_id").fetchall()
            else:
                rows = conn.execute(
                    "SELECT data FROM plans WHERE user_id=? ORDER BY created_at, plan_id", (user_id,)
                ).fetchall()
        return [WeekPlan.model_validate_json(r["data"]) for r in rows]

    def delete_plan(self, plan_id: str) -> None:
        with self._tx() as conn:
            conn.execute("DELETE FROM plans WHERE plan_id=?", (plan_id,))

    def set_plan_options(self, user_id: str, plan_ids: list[str]) -> None:
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO plan_options(user_id, plan_ids) VALUES (?, ?) "
                "ON CONFLICT(user_id) DO UPDATE SET plan_ids=excluded.plan_ids",
                (user_id, json.dumps(list(plan_ids), ensure_ascii=False)),
            )

    def get_plan_options(self, user_id: str) -> list[str]:
        with self._tx() as conn:
            row = conn.execute("SELECT plan_ids FROM plan_options WHERE user_id=?", (user_id,)).fetchone()
        return list(json.loads(row["plan_ids"])) if row is not None else []

    def delete_plan_options(self, user_id: str) -> None:
        with self._tx() as conn:
            conn.execute("DELETE FROM plan_options WHERE user_id=?", (user_id,))

    def list_plan_option_user_ids(self) -> list[str]:
        with self._tx() as conn:
            rows = conn.execute("SELECT user_id FROM plan_options ORDER BY user_id").fetchall()
        return [str(r["user_id"]) for r in rows]

    def set_active_plan(self, user_id: str, plan_id: str) -> None:
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO active_plans(user_id, plan_id) VALUES (?, ?) "
                "ON CONFLICT(user_id) DO UPDATE SET plan_id=excluded.plan_id",
                (user_id, plan_id),
            )

    def get_active_plan_id(self, user_id: str) -> str | None:
        with self._tx() as conn:
            row = conn.execute("SELECT plan_id FROM active_plans WHERE user_id=?", (user_id,)).fetchone()
        return str(row["plan_id"]) if row is not None else None

    def delete_active_plan(self, user_id: str) -> None:
        with self._tx() as conn:
            conn.execute("DELETE FROM active_plans WHERE user_id=?", (user_id,))

    def list_active_plan_entries(self) -> list[tuple[str, str]]:
        with self._tx() as conn:
            rows = conn.execute("SELECT user_id, plan_id FROM active_plans ORDER BY user_id").fetchall()
        return [(str(r["user_id"]), str(r["plan_id"])) for r in rows]

    # --- состояние плана ------------------------------------------------
    def save_plan_state(self, state: PlanState) -> None:
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO plan_states(plan_id, user_id, data) VALUES (?, ?, ?) "
                "ON CONFLICT(plan_id) DO UPDATE SET user_id=excluded.user_id, data=excluded.data",
                (state.plan_id, state.user_id, state.model_dump_json()),
            )

    def get_plan_state(self, plan_id: str) -> PlanState | None:
        with self._tx() as conn:
            row = conn.execute("SELECT data FROM plan_states WHERE plan_id=?", (plan_id,)).fetchone()
        return PlanState.model_validate_json(row["data"]) if row is not None else None

    def list_plan_states(self) -> list[PlanState]:
        with self._tx() as conn:
            rows = conn.execute("SELECT data FROM plan_states ORDER BY plan_id").fetchall()
        return [PlanState.model_validate_json(r["data"]) for r in rows]

    def delete_plan_state(self, plan_id: str) -> None:
        with self._tx() as conn:
            conn.execute("DELETE FROM plan_states WHERE plan_id=?", (plan_id,))

    # --- логи тренировок ------------------------------------------------
    def add_workout_log(self, log: WorkoutLog) -> None:
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO workout_logs(log_id, user_id, plan_id, date, data) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(log_id) DO UPDATE SET user_id=excluded.user_id, plan_id=excluded.plan_id, "
                "date=excluded.date, data=excluded.data",
                (log.log_id, log.user_id, log.plan_id, str(log.date or "")[:10], log.model_dump_json()),
            )

    def list_workout_logs(self, user_id: str | None = None) -> list[WorkoutLog]:
        with self._tx() as conn:
            if user_id is None:
                rows = conn.execute("SELECT data FROM workout_logs ORDER BY seq").fetchall()
            else:
                rows = conn.execute(
                    "SELECT data FROM workout_logs WHERE user_id=? ORDER BY seq", (user_id,)
                ).fetchall()
        return [WorkoutLog.model_validate_json(r["data"]) for r in rows]

    def delete_workout_log(self, log_id: str) -> None:
        with self._tx() as conn:
            conn.execute("DELETE FROM workout_logs WHERE log_id=?", (log_id,))

    def delete_workout_logs(self, user_id: str) -> None:
        with self._tx() as conn:
            conn.execute("DELETE FROM workout_logs WHERE user_id=?", (user_id,))

    # --- результаты адаптации -------------------------------------------
    def add_adaptation(self, user_id: str, result: AdaptationResult) -> None:
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO adaptation_results(user_id, data) VALUES (?, ?)",
                (user_id, result.model_dump_json()),
            )

    def list_adaptations(self, user_id: str) -> list[AdaptationResult]:
        with self._tx() as conn:
            rows = conn.execute(
                "SELECT data FROM adaptation_results WHERE user_id=? ORDER BY seq", (user_id,)
            ).fetchall()
        return [AdaptationResult.model_validate_json(r["data"]) for r in rows]

    def replace_adaptations(self, user_id: str, results: list[AdaptationResult]) -> None:
        with self._tx() as conn:
            conn.execute("DELETE FROM adaptation_results WHERE user_id=?", (user_id,))
            conn.executemany(
                "INSERT INTO adaptation_results(user_id, data) VALUES (?, ?)",
                [(user_id, item.model_dump_json()) for item in results],
            )

    def delete_adaptations(self, user_id: str) -> None:
        with self._tx() as conn:
            conn.execute("DELETE FROM adaptation_results WHERE user_id=?", (user_id,))

    def list_adaptation_user_ids(self) -> list[str]:
        with self._tx() as conn:
            rows = conn.execute("SELECT DISTINCT user_id FROM adaptation_results ORDER BY user_id").fetchall()
        return [str(r["user_id"]) for r in rows]

    # --- питание --------------------------------------------------------
    def save_nutrition_plan(self, plan: NutritionPlan) -> None:
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO nutrition_plans(user_id, data) VALUES (?, ?) "
                "ON CONFLICT(user_id) DO UPDATE SET data=excluded.data",
                (plan.user_id, plan.model_dump_json()),
            )

    def get_nutrition_plan(self, user_id: str) -> NutritionPlan | None:
        with self._tx() as conn:
            row = conn.execute("SELECT data FROM nutrition_plans WHERE user_id=?", (user_id,)).fetchone()
        return NutritionPlan.model_validate_json(row["data"]) if row is not None else None

    def list_nutrition_plans(self) -> list[NutritionPlan]:
        with self._tx() as conn:
            rows = conn.execute("SELECT data FROM nutrition_plans ORDER BY user_id").fetchall()
        return [NutritionPlan.model_validate_json(r["data"]) for r in rows]

    def list_nutrition_user_ids(self) -> list[str]:
        with self._tx() as conn:
            rows = conn.execute("SELECT user_id FROM nutrition_plans ORDER BY user_id").fetchall()
        return [str(r["user_id"]) for r in rows]

    def delete_nutrition_plan(self, user_id: str) -> None:
        with self._tx() as conn:
            conn.execute("DELETE FROM nutrition_plans WHERE user_id=?", (user_id,))

    # --- чат ------------------------------------------------------------
    def add_chat_message(self, user_id: str, message: dict[str, Any]) -> None:
        role = str(message.get("role", ""))
        payload = json.dumps(
            {k: _jsonable(v) for k, v in message.items()}, ensure_ascii=False
        )
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO chat_messages(user_id, role, data) VALUES (?, ?, ?)",
                (user_id, role, payload),
            )

    def list_chat_messages(self, user_id: str) -> list[dict[str, Any]]:
        with self._tx() as conn:
            rows = conn.execute(
                "SELECT data FROM chat_messages WHERE user_id=? ORDER BY seq", (user_id,)
            ).fetchall()
        return [json.loads(r["data"]) for r in rows]

    def replace_chat_messages(self, user_id: str, messages: list[dict[str, Any]]) -> None:
        with self._tx() as conn:
            conn.execute("DELETE FROM chat_messages WHERE user_id=?", (user_id,))
            for message in messages:
                conn.execute(
                    "INSERT INTO chat_messages(user_id, role, data) VALUES (?, ?, ?)",
                    (
                        user_id,
                        str(message.get("role", "")),
                        json.dumps({k: _jsonable(v) for k, v in message.items()}, ensure_ascii=False),
                    ),
                )

    def delete_chat_messages(self, user_id: str) -> None:
        with self._tx() as conn:
            conn.execute("DELETE FROM chat_messages WHERE user_id=?", (user_id,))

    def list_chat_user_ids(self) -> list[str]:
        with self._tx() as conn:
            rows = conn.execute("SELECT DISTINCT user_id FROM chat_messages ORDER BY user_id").fetchall()
        return [str(r["user_id"]) for r in rows]

    # --- вес тела -------------------------------------------------------
    def save_body_weights(self, user_id: str, entries: list[BodyWeightEntry]) -> None:
        with self._tx() as conn:
            conn.execute("DELETE FROM body_weights WHERE user_id=?", (user_id,))
            conn.executemany(
                "INSERT INTO body_weights(user_id, date, weight_kg) VALUES (?, ?, ?) "
                "ON CONFLICT(user_id, date) DO UPDATE SET weight_kg=excluded.weight_kg",
                [(user_id, item.date, float(item.weight_kg)) for item in entries],
            )

    def list_body_weights(self, user_id: str) -> list[BodyWeightEntry]:
        with self._tx() as conn:
            rows = conn.execute(
                "SELECT date, weight_kg FROM body_weights WHERE user_id=? ORDER BY date", (user_id,)
            ).fetchall()
        return [BodyWeightEntry(date=str(r["date"]), weight_kg=float(r["weight_kg"])) for r in rows]

    def list_body_weight_user_ids(self) -> list[str]:
        with self._tx() as conn:
            rows = conn.execute("SELECT DISTINCT user_id FROM body_weights ORDER BY user_id").fetchall()
        return [str(r["user_id"]) for r in rows]

    def delete_body_weights(self, user_id: str) -> None:
        with self._tx() as conn:
            conn.execute("DELETE FROM body_weights WHERE user_id=?", (user_id,))

    # --- служебное ------------------------------------------------------
    def clear_user(self, user_id: str) -> None:
        with self._tx() as conn:
            for table in _USER_TABLES:
                conn.execute(f"DELETE FROM {table} WHERE user_id=?", (user_id,))

    def clear_all(self) -> None:
        with self._tx() as conn:
            for table in _USER_TABLES:
                conn.execute(f"DELETE FROM {table}")

    def stats(self) -> dict[str, int]:
        tables = (
            "profiles",
            "plans",
            "plan_options",
            "active_plans",
            "plan_states",
            "workout_logs",
            "adaptation_results",
            "nutrition_plans",
            "chat_messages",
            "body_weights",
        )
        with self._tx() as conn:
            return {t: int(conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]) for t in tables}

    def version_token(self, user_id: str | None = None) -> str:
        """Дешёвый отпечаток состояния БД для ключей ``@st.cache_data``."""
        tables: tuple[tuple[str, str], ...] = (
            ("profiles", "updated_at"),
            ("plans", "created_at"),
            ("plan_options", "user_id"),
            ("active_plans", "plan_id"),
            ("plan_states", "plan_id"),
            ("workout_logs", "seq"),
            ("adaptation_results", "seq"),
            ("nutrition_plans", "user_id"),
            ("chat_messages", "seq"),
            ("body_weights", "date"),
        )
        params: tuple[Any, ...] = ()
        where = ""
        if user_id is not None:
            where = " WHERE user_id=?"
            params = (user_id,)
        parts: list[str] = []
        with self._tx() as conn:
            for table, column in tables:
                sql = f"SELECT COUNT(*), COALESCE(MAX({column}), '') FROM {table}{where}"
                row = conn.execute(sql, params).fetchone()
                parts.append(f"{table}:{row[0]}:{row[1]}")
        return "|".join(parts)


def _jsonable(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    return str(value)
