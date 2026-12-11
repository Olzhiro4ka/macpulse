# P11. Гонка нативного smoke при записи SQLite

Первый push прошёл, а в [PR CI](https://github.com/Olzhiro4ka/macpulse/actions/runs/48857819303) повтор упал. Сокращённая фактическая диагностика из `gh run view 48857819303 --log-failed`:

```text
File "scripts/native-smoke.py", line 41, in main
    assert data
AssertionError
Process completed with exit code 1.
```

Исходный P07 требует проверять реальный сборщик в macOS. Уточнение P11: «Воспроизведи порядок ready, снимок в памяти, пустая история, первый снимок SQLite. Дай smoke ограниченное ожидание истории и добавь регрессию. Сохрани семантику /health». Тест `test_native_smoke_waits_for_sqlite_after_live_readiness` до изменения упал на том же `assert data`. Сервис публиковал кэш перед commit SQLite, поэтому оба ответа были допустимы.

Diff добавляет ожидание ответа с первой строкой истории максимум 10 секунд, с шагом 250 мс. По истечении времени smoke выдаёт конкретное сообщение о SQLite. Нативный сборщик, API и контракт готовности сохранены. Повторный целевой pytest, полный pytest и smoke на Mac прошли. Исправление проверяется повторно в итоговом CI.

CodeRabbit P11 остановился на квоте CLI.
