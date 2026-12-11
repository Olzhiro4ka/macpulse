# P04. План и условия выполнения

Репозиторий Git и рабочие материалы находятся в выделенной папке MacPulse. GitHub подтвердил видимость PRIVATE и права ADMIN для [Olzhiro4ka/macpulse](https://github.com/Olzhiro4ka/macpulse). Основная ветка main, реализация через feature/macpulse-mvp, затем PR. Авторизация CLI проверена запросом `gh api user`.

| Карточка | Приоритет | Оценка | Зависит от | Состояние при P04 |
|---|---|---|---|---|
| P01–P04 Анализ, требования, архитектура и окружение | P0 | 6–9 ч | — | Готово |
| P05a [Нативный сборщик, история, процессы](https://github.com/Olzhiro4ka/macpulse/issues/1) | P0 | 8–12 ч | P03 | К работе |
| P05b–c [Интерфейс и дополнительные сервисы](https://github.com/Olzhiro4ka/macpulse/issues/2) | P0 | 18–25 ч | P05a | Запланировано |
| P06–P12 [Приёмка, поставка и эксплуатация](https://github.com/Olzhiro4ka/macpulse/issues/3) | P0 | 24–35 ч | P05 | Запланировано |
| F09 Подробнее о датчиках | P2 | 10–16 ч | Проверенный источник, доступ к оборудованию | Отложено |

Kanban отражён состояниями карточек и Issues. Перед закрытием карточки код проходит форматирование, тесты сценариев, проверку CodeRabbit и документирование фактических результатов. Для релиза отдельно требуется прогон CI.

## Команды

```sh
uv sync --locked
uv run --locked ruff check
uv run --locked ruff format --check
uv run --locked pytest
npm --prefix frontend ci
npm --prefix frontend run lint
npm --prefix frontend run typecheck
npm --prefix frontend test
npm --prefix frontend run build
(cd frontend && npx playwright install chromium)
npm --prefix frontend run e2e
```

Стенд: macOS 26.6.2 arm64, Python 3.12, uv 0.12.5, Node 24.14.1, npm 11.11.0. Установлены Command Line Tools. Для архитектуры продукта достаточно Python и браузера, сборка Xcode не требуется.

GitHub Projects требует дополнительного scope `read:project`; проверка `gh project list` остановилась на авторизации. Доска ведётся в таблице выше.

CodeRabbit завершил просмотр: 0 подтверждённых замечаний, 1 вопрос о браузере Playwright. Воспроизведение с чистым кэшем требует установки Chromium. Команда включена в последовательность.
