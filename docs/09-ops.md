# P09. DevOps и диагностика

Приложение на хосте macOS запускается через `scripts/launch.sh` и привязывается к loopback. Docker и Kubernetes исполняют только demo-режим. Linux VM не видит процессы macOS.

```sh
docker compose up --build --wait
curl -f http://127.0.0.1:8765/health
curl -f http://127.0.0.1:8765/metrics
docker compose down
```

Compose публикует порт 8765 на 127.0.0.1. Сервис работает с UID 10001, read-only rootfs и томом данных. Для demo-контейнера задано совпадение порта с Host, проверка Host и Origin действует и в контейнерной конфигурации. Используйте loopback-публикацию из примера.

## Kubernetes

Загрузите `macpulse-demo:1.0.0` в рантайм локального кластера. Пример использует ClusterIP, exec probes, лимиты CPU/RAM и временный том.

```sh
kubectl apply --dry-run=server -f deploy/kubernetes/demo.yaml
kubectl apply -f deploy/kubernetes/demo.yaml
kubectl port-forward --address 127.0.0.1 svc/macpulse-demo 8765:8765
```

Проверка на Kubernetes v1.35.0+k3s1 выполнена серверным dry-run: Deployment и Service приняты. Создания workloads в кластере и проверки исполнения probes там не проводились.

## Наблюдаемость

`/health` проверяет свежесть нативного или demo-снимка. `/metrics` возвращает счётчики запросов, 4xx/5xx и гистограмму задержки в Prometheus-формате. Поля стабильны и не содержат показания компьютера. JSON-логи пишутся в stderr и в `native.log` или `demo.log` с ротацией 1 МиБ и тремя архивами. Лог запросов содержит метод, статус и длительность для мутаций и ошибок.

Ruff и 18 pytest прошли. Тесты проверяют счётчики, гистограмму, отсутствие данных запроса в метриках и ротацию файлов.

Docker Desktop не предоставил сокет. Сборка и запуск выполнены через доступный Colima, Docker 29.5.2 linux aarch64. `docker compose config -q`, `compose build` и `compose up -d --wait` прошли. Проверены healthy, `/health` (demo/ready), `/metrics` и UID 10001. Тестовые контейнер и сеть удалены через `compose down`.

CodeRabbit P09 остановился на квоте CLI.
