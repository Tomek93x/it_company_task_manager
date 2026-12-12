# Wdrożenie: k3s, Helm, wspólny Postgres i Redis

Aplikacja działa pod adresem **https://tasks.tomaszherman.eu** na tym samym serwerze k3s co
JobRadar i Airport Service. Serwer, Traefik, cert-manager, wspólny Postgres i Redis opisuje
[deploy.md w repozytorium JobRadar](https://github.com/Tomek93x/jobradar/blob/main/docs/deploy.md#wdrożenie-produkcyjne-tomaszhermaneu).
Tu jest tylko to, co dotyczy Task Managera.

## Co trafia do klastra

Chart: `deploy/helm/task-manager`, wartości produkcyjne: `deploy/helm/values-prod.yaml`,
release `task-manager` w przestrzeni nazw `tasks`.

| Komponent | Zasób | Uwagi |
|---|---|---|
| Web (gunicorn) | Deployment + Service | 2 procesy × 2 wątki; `/health/` (liveness), `/ready/` (readiness, sprawdza bazę) |
| Celery worker | Deployment, strategia Recreate | powiadomienia, przypomnienia o terminach, reset demo |
| Celery beat | Deployment, 1 replika, Recreate | harmonogram: przypomnienia co godzinę, reset demo o 3:30, czyszczenie o 4:10 |
| Migracje | Job na każdą rewizję wydania | `migrate` i idempotentny `seed_demo`; pozostałe pody czekają w init container (`wait_for_db --migrated`) |
| Załączniki | PVC 1 GiB (local-path) | `helm.sh/resource-policy: keep`: przetrwa `helm uninstall` |
| Ingress | Traefik | TLS z `letsencrypt-prod`, przekierowanie HTTP → HTTPS (middleware `infra-redirect-https`) |
| Baza | wspólny Postgres 17 (`infra`) | własna baza i rola `tasks` (`create-app-db`) |
| Kolejka | wspólny Redis (`infra`) | baza **/1** (/0 JobRadar, /2 ksef-hub) |

Każdy kontener działa jako UID 10001, z systemem plików tylko do odczytu, bez uprawnień
(`capabilities: drop: [ALL]`), z limitami pamięci. Statyczne pliki są w obrazie (WhiteNoise),
więc nie ma osobnego nginx.

## Obraz

CI (`.github/workflows/ci.yml`) po każdym pushu do `main` publikuje
`ghcr.io/tomek93x/it_company_task_manager:sha-<7 znaków commita>` i `:latest`, ale dopiero po
testach, lincie, sprawdzeniu chartu (helm lint, kubeconform) i smoke teście obrazu.
Pakiet w GHCR jest publiczny, więc klaster pobiera go bez sekretu.

## Pierwsze wdrożenie

Wszystkie polecenia na serwerze (`ssh admin@tomaszherman.eu`); sekrety tylko w zmiennych
powłoki, nie trafiają do plików ani do historii.

```bash
# 1. Baza i rola (hasło: tylko hex, bo trafia do URL)
DB_PASS=$(openssl rand -hex 32)
printf '%s' "$DB_PASS" | sudo create-app-db tasks

# 2. Sekret aplikacji (hasło Redisa z sekretu infra)
REDIS_PASS=$(kubectl -n infra get secret infra-redis -o jsonpath='{.data.REDIS_PASSWORD}' | base64 -d)
kubectl create namespace tasks
kubectl -n tasks create secret generic task-manager-secrets \
  --from-literal=DJANGO_SECRET_KEY="$(openssl rand -base64 48 | tr -d '\n')" \
  --from-literal=DATABASE_URL="postgresql://tasks:$DB_PASS@postgres.infra.svc.cluster.local:5432/tasks" \
  --from-literal=REDIS_URL="redis://:$REDIS_PASS@redis.infra.svc.cluster.local:6379/1"
unset DB_PASS REDIS_PASS

# 3. Chart (z repozytorium: scp -r deploy/helm admin@tomaszherman.eu:task-manager-deploy)
cd ~/task-manager-deploy
helm upgrade --install task-manager task-manager -n tasks -f values-prod.yaml \
  --set image.tag=sha-<commit> --wait --timeout 10m
```

Kolejność startu: Job `task-manager-migrate-1` czeka na bazę, migruje i ładuje firmę demo;
web, worker i beat czekają w init container, aż schemat będzie aktualny.

## Sprawdzenie

```bash
kubectl -n tasks get pods                         # web, worker, beat Running; migrate Completed
kubectl -n tasks get certificate                  # READY: True
kubectl -n tasks logs deploy/task-manager-beat    # "Scheduler: Sending due task ..."
curl -sI https://tasks.tomaszherman.eu/health/    # HTTP/2 200
```

Potem w przeglądarce: „Wypróbuj demo”, przeciągnięcie karty na tablicy, dzwonek powiadomień.

Konto administratora (panel `/admin/`):
`kubectl -n tasks exec -it deploy/task-manager-web -- python manage.py createsuperuser`.

## Nowa wersja i rollback

```bash
scp -r deploy/helm admin@tomaszherman.eu:task-manager-deploy     # gdy zmienił się chart
ssh admin@tomaszherman.eu
cd ~/task-manager-deploy
helm upgrade task-manager task-manager -n tasks -f values-prod.yaml --set image.tag=sha-<commit> --wait
helm history task-manager -n tasks
helm rollback task-manager <rewizja> -n tasks
```

Rollback nie cofa migracji bazy; migracje danych w tym projekcie mają funkcje odwrotne
(`manage.py migrate catalog <numer>`), ale sprawdź je najpierw na kopii.

## Demo

- Przycisk „Wypróbuj demo” loguje jako Alex Morgan, lider zespołu Web & Mobile (konto bez
  hasła; `DEMO_ENABLED=1`).
- Celery beat o 3:30 przywraca dane demo (`reset_demo_data`): usuwa wszystko poza
  superużytkownikami i ładuje firmę od nowa, z historią i powiadomieniami.
- Wyłączenie: `--set config.DEMO_ENABLED="0"` (znika przycisk i nocny reset).

## Kopie zapasowe

Baza `tasks` jest w kopiach `pg-backup` (codziennie 3:15, opis w repozytorium JobRadar).
Załączniki leżą na PVC `task-manager-media`; w demo są odtwarzalne, więc nie mają osobnej kopii.

## Rozwiązywanie problemów

| Objaw | Przyczyna i rozwiązanie |
|---|---|
| Pody wiszą na `Init:0/1` | Czekają na migrację: `kubectl -n tasks logs job/task-manager-migrate-<N> -c migrate`. |
| `CreateContainerConfigError` | Brak sekretu `task-manager-secrets` albo klucza w nim (`kubectl -n tasks describe pod …`). |
| Brak powiadomień o terminach | `kubectl -n tasks logs deploy/task-manager-beat` i `deploy/task-manager-worker`; błąd połączenia z Redisem to zwykle złe hasło w `REDIS_URL`. |
| 400 Bad Request | Host spoza `ALLOWED_HOSTS` (ustawiany z `ingress.host`). |
| 403 CSRF przy logowaniu | `CSRF_TRUSTED_ORIGINS` też pochodzi z `ingress.host`; sprawdź, czy wejście jest przez HTTPS. |
