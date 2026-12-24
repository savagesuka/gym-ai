# gym-ai

Система нейронного поиска (Neural Information Retrieval) и RAG-агент для составления индивидуальных программ тренировок и питания.

Стек: Python, Streamlit, мультиязычные эмбеддинги и векторный индекс, LLM-агент, SQLite для хранения состояния пользователя.

## Roadmap

План работ, распределение задач по ролям (DATA, RAG, AGENT, UI), вехи и критерии приёмки — в [ROADMAP.md](ROADMAP.md).

## Возможности

- **Онбординг** — визард из 5 шагов (о себе, цель/опыт/оборудование, здоровье/сон/шаги, питание, проверка) с валидацией, расчётом BMI/BMR/TDEE/КБЖУ, предупреждениями и редактированием профиля.
- **Программа** — 3 варианта недельного плана (щадящий / сбалансированный / интенсивный), сравнение, обоснование, источники из базы знаний, выбор активного плана и пересборка.
- **Тренировка** — лог подходов (вес, повторы, RPE, «выполнен»), добавление/удаление подходов, самочувствие, боль по зонам, завершение тренировки → экран адаптации «было → стало и почему» с флагами → следующая тренировка; история с деталями.
- **Питание** — цели КБЖУ, меню на 7 дней, замена блюда, смена цели с пересчётом, учёт ограничений, дисклеймер.
- **Прогресс** — вес тела (график и тренд), недельный объём нагрузки, посещаемость, личные рекорды e1RM, готовность по неделям, сводка агента.
- **Чат** — подсказки-сценарии, действия агента, источники из базы знаний, история в SQLite, обработка ошибок с кнопкой «Повторить».
- **Две темы оформления** — «Тема 1» (розовая с лавандой) и «Тема 2» (шалфей, аква, мята и лаванда) с фоновыми обоями из силуэтов спортивного инвентаря — переключение в сайдбаре или через `?theme=theme1|theme2`.
- **Демо-режим** (`USE_MOCKS=1`) без ключей и **real-режим** (`USE_MOCKS=0`) с retrieval/LLM; при ошибке инициализации real-режима приложение показывает понятное сообщение и кнопку перехода в демо-режим.

## Структура

```
data/                  данные data-v1.0 (упражнения, KB, golden set, фикстуры), data/app.db (SQLite, в .gitignore)
src/gym_ai/retrieval/  RAG: эмбеддер, чанкер, индекс, retriever, query understanding, фасад
src/gym_ai/agent/      LLM-планировщик, адаптация, питание, оркестратор чата
src/gym_ai/domain/     калькуляторы (BMI/BMR/TDEE/КБЖУ, e1RM)
src/gym_ai/storage/    SQLite-хранилище UI: db.py, repository.py, store.py (адаптер под GymServices)
src/gym_ai/ui/         Streamlit-приложение: app.py, theme.py, components.py, state.py, navigation.py, screens/
.streamlit/            config.toml (тема по умолчанию), themes/ (пресеты theme1/theme2)
scripts/               build_index.py, eval_retrieval.py, seed_demo.py, eval_agent.py, валидаторы DATA
tests/                 юнит/контрактные тесты, test_storage.py, test_ui_smoke.py
reports/               отчёты (retrieval_eval.md, agent_eval.md, data_handoff.md)
docs/                  документация (embeddings_choice.md, DATA_CARD.md, kb_guide.md, e2e_checklist.md)
```

## RAG (retrieval) — быстрый старт

```bash
pip install -r requirements.txt
python scripts/build_index.py --exercises data/exercises.json --kb data/kb --out artifacts/index
python scripts/eval_retrieval.py --index artifacts/index --queries data/eval/retrieval_queries.json --mode hybrid
pytest -q -m "not slow"
```

Подробности — в [src/gym_ai/retrieval/README.md](src/gym_ai/retrieval/README.md) и [reports/retrieval_eval.md](reports/retrieval_eval.md).

## UI (Streamlit) — быстрый старт

```bash
pip install -r requirements.txt
python scripts/seed_demo.py --reset
streamlit run src/gym_ai/ui/app.py
```

Откройте [http://localhost:8501](http://localhost:8501). Скрипт `seed_demo.py` создаёт демо-пользователя `demo` в `data/app.db`: профиль Анны (похудение, новичок, 3 дня в неделю, зал), активный план, 3 недели истории тренировок и адаптаций, 4 замера веса, план питания и несколько сообщений чата. Флаг `--reset` пересоздаёт демо-пользователя, без флага скрипт идемпотентен.

Без seed-данных просто откройте приложение и пройдите онбординг: профиль сохранится в SQLite и переживёт перезапуск.

### Две темы оформления

| Тема | Настроение | Палитра |
|---|---|---|
| **Тема 1** (`theme1`) | розовая, мягкие округлые формы | розовый `#FF5C9E`, лаванда `#9B7BFF`, мятный акцент, кремово-розовый фон |
| **Тема 2** (`theme2`) | свежая, спортивная, прохладная | шалфей `#545C52`, мята `#98E2C6`, аква `#BFEDEF`, лаванда `#C4B7CB`, серо-голубой `#BBC7CE` |

Обе темы используют шрифт **Share Tech Mono** (латиница, цифры и символы — как на референсе) с кириллицей в **Consolas** (как на референсе) и фолбэком **Roboto Mono** на других ОС, фоновые обои с ненавязчивыми силуэтами гантелей, гирь, блинов, шейкера и секундомера (плитка SVG, как обои в Telegram) и увеличенный логотип в сайдбаре. Старые ключи `pink` и `burgundy` поддерживаются как алиасы `theme1` и `theme2`.

Как переключить:

- кнопки **«Тема 1» / «Тема 2»** в сайдбаре (работает сразу, без перезапуска);
- query-параметр в URL: `?theme=theme1` или `?theme=theme2` (например, `http://localhost:8501/program?theme=theme2`);
- переменная окружения `GYM_UI_THEME=theme1|theme2` (тема по умолчанию);
- статические пресеты `.streamlit/themes/theme1.toml` и `.streamlit/themes/theme2.toml` — можно скопировать блок `[theme]` в `.streamlit/config.toml`, если нужна своя тема для всего окружения/деплоя.

### Переменные окружения

| Переменная | Назначение | По умолчанию |
|---|---|---|
| `USE_MOCKS` | `1` — демо-режим (mock-retrieval и MockLLM), `0` — real-режим | `1` |
| `GYM_DB_PATH` | путь к SQLite-файлу (относительно корня репозитория или абсолютный) | `data/app.db` |
| `GYM_UI_THEME` | тема по умолчанию: `theme1` или `theme2` | `theme1` |
| `INDEX_DIR` | каталог собранного FAISS-индекса для real-режима | `artifacts/index` |
| `LLM_PROVIDER`, `LLM_MODEL`, `LLM_BASE_URL`, `LLM_API_KEY` | параметры LLM для real-режима (см. `.env.example`) | `mock` |
| `EMBEDDING_MODEL`, `RETRIEVAL_MODE` | модель эмбеддингов и режим поиска RAG | см. `.env.example` |

### Real-режим (USE_MOCKS=0)

1. Соберите индекс: `python scripts/build_index.py --exercises data/exercises.json --kb data/kb --out artifacts/index --force`.
2. Скопируйте `.env.example` в `.env`, укажите `LLM_PROVIDER`/`LLM_MODEL`/`LLM_API_KEY` (или `LLM_PROVIDER=ollama` и `LLM_BASE_URL`) и `USE_MOCKS=0`.
3. При необходимости создайте демо-данные: `python scripts/seed_demo.py --reset`.
4. Запустите `streamlit run src/gym_ai/ui/app.py`.

Сервисы инициализируются один раз на процесс (`@st.cache_resource`), агрегаты прогресса кэшируются через `@st.cache_data` с ключом-версией данных из SQLite. Если индекс не собран или LLM/зависимости недоступны, приложение не падает: показывается экран ошибки с командой для исправления и кнопкой **«Перейти в демо-режим (mock)»**.

## Хранилище (SQLite)

`src/gym_ai/storage/` — SQLite-файл `data/app.db` (путь из `GYM_DB_PATH`, в `.gitignore`). Таблицы: `profiles`, `plans`, `plan_options`, `active_plans`, `plan_states`, `workout_logs`, `adaptation_results`, `nutrition_plans`, `chat_messages`, `body_weights`. `SqliteStore` повторяет интерфейс `InMemoryStore` из K-2, поэтому `GymServices(store=SqliteStore(...))` работает без изменения контракта, а экраны обращаются только к `services.py`. `init_db()` идемпотентен, `sqlite3`-соединения короткие (WAL).

## Тесты и линтер

```bash
pytest -q tests/test_storage.py tests/test_ui_smoke.py   # Storage + AppTest smoke UI
pytest -q -m "not slow"                                  # все быстрые тесты
ruff check src scripts tests
```

`tests/test_storage.py` проверяет схему БД, репозиторий, интерфейс `SqliteStore`, сохранение данных между «перезапусками» и идемпотентность `seed_demo.py`. `tests/test_ui_smoke.py` на `streamlit.testing.v1.AppTest` прогоняет все экраны, переключение тем, онбординг-визард, логирование тренировки и экран адаптации, замену блюда и смену цели, добавление веса, чат с подсказками/ошибкой/повтором и fallback real → mock. Ручной e2e-чек-лист — в [docs/e2e_checklist.md](docs/e2e_checklist.md).

## Известные ограничения и дисклеймер

- Это учебный проект: сервис не ставит диагнозы, не назначает лечение и не заменяет врача; при хронических заболеваниях, беременности, боли и травмах согласуйте тренировки и рацион со специалистом.
- Локально проверены демо-режим (`USE_MOCKS=1`), Storage и UI-тесты. Real-режим требует установки тяжёлых зависимостей из `requirements.txt` (`sentence-transformers`, `faiss-cpu`, `openai` и др.), сборки индекса и ключей LLM — проверьте его на целевом окружении.
- Деплой на Streamlit Community Cloud не выполнялся (entrypoint — `src/gym_ai/ui/app.py`, секреты `LLM_*`, индекс нужно собрать при старте или положить готовый артефакт).
- В боковой панели можно создать локальный аккаунт и переключаться между аккаунтами. Новая сессия открывается под `demo`. Паролей нет, все профили доступны любому посетителю приложения. Используйте только в доверенной среде. При смене аккаунта несохранённые черновики сбрасываются. В разделе «Чат» можно удалить всю переписку текущего аккаунта с подтверждением. Изменения планов при этом сохраняются.
- История чата хранится в SQLite; блок «Источники» отображается для последнего ответа в текущей сессии (цитаты не сохраняются в истории сообщений).
