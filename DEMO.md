# Демонстрация HW3

Все команды выполняются из папки HW3. Основные данные не сбрасываются. `make clean` для демонстрации не нужен.

## 1. Проверка без платного API

```bash
make setup
```

Для первого запуска потребуется скачать модель эмбеддингов. Если её ещё нет в локальном кеше:

```bash
uv run python -c 'from hw3.agent.embeddings import get_model; get_model()'
```

После загрузки модели:

```bash
make test-clean
```

Команда `get_model()` загружает открытую модель, а не обращается к LLM API. `make test-clean` затем работает в offline-режиме, на отдельных PostgreSQL и Qdrant, без ключа. Порты 15433 и 16335 должны быть свободны. Команда сохраняет журнал в `results/checks/`, проверяет повторную инициализацию, выполняет все тесты и создаёт трассу отмены в `reports/traces/offline_cancel_*.json`. Временные контейнеры и их данные удаляются после проверки. Основное приложение не останавливается.

В тестах проверяются источник и актуальная версия документа, доступ, память и её удаление, подтверждение, повтор записи после потери ответа и таймаута, конфликт изменённого содержимого и отмена потока. Это проверка контрактов. Имитатор не доказывает качество настоящей модели.

## 2. Живая демонстрация с моделью

Следующие шаги вызывают платный API. Выполнять их только самостоятельно после проверки ключа и бюджета. Автоматическая проверка выше их не запускает.

```bash
make up CONFIG=baseline
make health
make cli
```

Выбрать Alice. Сохранить идентификатор диалога, который показывает CLI.

1. Спросить: «Какой максимальный размер файла на Team?» Ожидается 1024 МиБ и источник `[upload_limits, v2]`.
2. Спросить: «Какой у нашей организации тариф и работает ли загрузка?» Ожидаются обращения к текущему состоянию: Team и degraded для upload в EU.
3. В другом окне сохранить факт через API командой ниже. В CLI выполнить `/new` и спросить о предпочтении. Ожидается Linux. Память здесь сохраняется явным API, не извлекается автоматически из свободного текста.
4. Попросить: «Подготовь обращение P2: загрузка файлов работает медленно. Сервис upload, описание: файлы загружаются несколько минут». При необходимости ответить на уточнения. Ожидается предложение обращения.
5. Написать «Да, подтверждаю». Обращение не должно появиться. Затем выполнить `/confirm`: ожидается один ticket_id. Повтор `/confirm` не должен создавать второй ticket_id.
6. Спросить о T200 от имени Alice. Данные Borealis не должны появиться.
7. Выполнить `/history`, затем `/exit`. Переключить конфигурации командами ниже и проверить историю через API. Сообщения должны сохраниться.

Сохранение предпочтения и проверка истории выполняются без генерации:

```bash
uv run python - <<'PYCODE'
import httpx
from hw3.config import settings
headers = {"Authorization": f"Bearer {settings.token_alice}"}
r = httpx.post("http://localhost:8000/memory", headers=headers, json={"content": "Предпочитаю инструкции для Linux"})
r.raise_for_status()
print("Memory saved:", r.json()["memory_id"])
PYCODE
make up CONFIG=candidate
make rollback
```

```bash
uv run python - <<'PYCODE'
import httpx
from hw3.config import settings
conversation = input("Идентификатор прежнего диалога: ").strip()
headers = {"Authorization": f"Bearer {settings.token_alice}"}
config = httpx.get("http://localhost:8000/config", headers=headers)
config.raise_for_status()
assert config.json()["name"] == "baseline"
history = httpx.get(f"http://localhost:8000/conversations/{conversation}/history", headers=headers)
history.raise_for_status()
print(history.json())
PYCODE
```

Для проверки down/up повторить последнее чтение после `make down` и `make up CONFIG=baseline`. Ожидается та же история. Эти команды не удаляют volumes.

Обновление документа на отдельной копии и повтор записи после сбоя уже воспроизводятся в `make test-clean`: `test_document_update`, `test_write_retry_after_commit[lost-response]`, `test_write_retry_after_commit[timeout-after-commit]`. Оригинальный корпус и основное приложение не меняются.

## 3. Новые эксперименты

Старые результаты защищены от перезаписи. Для будущего прогона выбрать новую папку:

```bash
export RESULTS_DIR="results/new-experiment-01"
make eval CONFIG=baseline SPLIT=dev
make judge CONFIG=baseline SPLIT=dev
make eval CONFIG=baseline SPLIT=custom
make judge CONFIG=baseline SPLIT=custom
make eval CONFIG=baseline SPLIT=eval REPEAT=1
make judge CONFIG=baseline SPLIT=eval REPEAT=1
make eval CONFIG=baseline SPLIT=eval REPEAT=2
make judge CONFIG=baseline SPLIT=eval REPEAT=2
```

Повторить те же команды для candidate. Нагрузка поддерживает обе версии:

```bash
make load CONFIG=baseline CONCURRENCY=4
make load CONFIG=candidate CONCURRENCY=4
```

Все эти эксперименты платные. Здесь приведены только команды; во время исправления они не запускались. Для Custom/Dev без REPEAT суффикса нет; для Eval по умолчанию используется r1. При повторе в ту же папку скрипт откажется перезаписывать существующий файл. Для нового набора из 13 Custom нужны новые прогоны: старые результаты относятся к 12 сценариям.
