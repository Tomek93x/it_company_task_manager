# IT Company Task Manager

[![CI](https://github.com/Tomek93x/it_company_task_manager/actions/workflows/ci.yml/badge.svg)](https://github.com/Tomek93x/it_company_task_manager/actions/workflows/ci.yml)

Projekt portfolio: menedżer zadań dla firmy IT. Projekty i zespoły, tablica Kanban
z przeciąganiem, terminy i priorytety, komentarze, załączniki i historia zmian, dashboard
z wykresami, powiadomienia w aplikacji z przypomnieniami w tle (Celery) oraz udokumentowane
REST API. Django + HTMX + Tailwind, wdrożone na Kubernetes (k3s) przez Helm.

## Demo

**https://tasks.tomaszherman.eu**: przycisk „Wypróbuj demo” loguje jednym kliknięciem jako
Alex Morgan, lider zespołu Web & Mobile w fikcyjnej firmie Nimbus Software (3 zespoły,
12 osób, 5 projektów, 28 zadań z historią). Dane demo wracają do stanu początkowego co noc.
Dokumentacja API: **https://tasks.tomaszherman.eu/api/docs/**.

## Co umie

- **Projekty i zespoły:** zespół ma lidera i członków, projekt należy do zespołu, ma status,
  termin i pasek postępu.
- **Zadania:** wiele osób przypisanych do zadania, priorytet (Low–Urgent), termin, etykiety,
  typ i status (To do, In progress, Review, Done).
- **Kanban:** przeciąganie kart między kolumnami i w obrębie kolumny (SortableJS + HTMX),
  na telefonie menu „Przenieś do”; każda zmiana zapisuje się w historii.
- **Wyszukiwanie i filtry:** tekst, status, priorytet, osoba, projekt, etykieta, termin
  (po terminie, dziś, ten tydzień, zakres dat), „moje”, sortowanie; filtry działają na żywo
  i trafiają do adresu strony.
- **Komentarze, załączniki (limit rozmiaru i typów), historia zmian** z różnicami pól
  („priorytet: Normal → High”).
- **Dashboard:** zadania otwarte, po terminie, na ten tydzień i ukończone w ostatnich 7 dniach;
  obciążenie osób według priorytetu, ukończone zadania dziennie (Chart.js), postęp projektów,
  ostatnia aktywność. Każdy wykres ma widok tabeli.
- **Powiadomienia:** przypisanie, komentarz, zmiana statusu, zbliżający się i przekroczony
  termin. Dzwonek odświeżany przez HTMX, przypomnienia co godzinę z Celery beat, bez duplikatów.
- **Role:** administrator, lider zespołu, pracownik (tabela niżej). Te same reguły obowiązują
  w widokach, szablonach i API.
- **REST API:** DRF, token albo sesja, filtry takie jak w interfejsie, przenoszenie zadań,
  komentarze, powiadomienia; OpenAPI 3 ze Swagger UI i ReDoc; limity zapytań.
- **Wygląd:** jeden system komponentów w Tailwind, tryb jasny i ciemny, pełna obsługa
  telefonu, puste stany, szkielety ładowania, toasty, pasek postępu żądań HTMX.

## Zrzuty ekranu

| Dashboard | Dashboard (tryb ciemny) |
|---|---|
| ![Dashboard](docs/screenshots/dashboard-desktop-light.png) | ![Dashboard, tryb ciemny](docs/screenshots/dashboard-desktop-dark.png) |
| **Tablica Kanban** | **Zadanie: komentarze, załączniki, historia** |
| ![Tablica Kanban](docs/screenshots/board-desktop-light.png) | ![Szczegóły zadania](docs/screenshots/task-desktop-dark.png) |
| **Lista zadań z filtrami** | **REST API (Swagger UI)** |
| ![Lista zadań](docs/screenshots/tasks-desktop-light.png) | ![Swagger UI](docs/screenshots/api-desktop-light.png) |
| **Strona startowa** | **Powiadomienia** |
| ![Strona startowa](docs/screenshots/landing-desktop-light.png) | ![Powiadomienia](docs/screenshots/notifications-desktop-light.png) |

Telefon:

| Dashboard | Tablica | Zadanie | Strona startowa |
|---|---|---|---|
| ![Dashboard na telefonie](docs/screenshots/dashboard-phone-light.png) | ![Tablica na telefonie](docs/screenshots/board-phone-dark.png) | ![Zadanie na telefonie](docs/screenshots/task-phone-light.png) | ![Strona startowa na telefonie](docs/screenshots/landing-phone-dark.png) |

Zrzuty robi `scripts/screenshots.py` (Playwright, konto demo, desktop i telefon, oba motywy).

## Architektura

```mermaid
flowchart LR
    browser[Przeglądarka<br/>HTMX, SortableJS, Chart.js] -->|HTTPS| traefik[Traefik + cert-manager]
    client[Klient API] -->|Token| traefik
    traefik --> web[web: gunicorn + Django<br/>widoki, REST API, WhiteNoise]
    web --> pg[(PostgreSQL 17<br/>wspólny, własna baza)]
    web -->|zadania| redis[(Redis /1)]
    beat[Celery beat<br/>harmonogram] --> redis
    redis --> worker[Celery worker<br/>przypomnienia, reset demo]
    worker --> pg
    web --- media[(PVC: załączniki)]
    worker --- media
    job[Job migracji<br/>migrate + seed] --> pg
```

- **Jeden obraz, cztery role:** web, worker, beat i Job migracji uruchamiają ten sam obraz
  z innym poleceniem. Web, worker i beat czekają, aż migracje się skończą.
- **Warstwa usług** (`catalog/services.py`): tworzenie, edycja i przenoszenie zadań,
  komentarze i załączniki przechodzą przez jedno miejsce, które zapisuje historię i wysyła
  powiadomienia. Korzystają z niej widoki HTML i API, więc zachowują się tak samo.
- **Uprawnienia** (`catalog/permissions.py`): zwykłe funkcje (`can_edit_task(user, task)`),
  używane w mixinach widoków, filtrach szablonów i klasach uprawnień DRF.
- **Filtry** (`catalog/filters.py`): jeden `TaskFilter` (django-filter) dla listy zadań i API.

### Role i uprawnienia

| | Administrator | Lider zespołu | Pracownik |
|---|---|---|---|
| Przeglądanie wszystkiego | tak | tak | tak |
| Zadania: tworzenie | wszędzie | w projektach swoich zespołów | w projektach swojego zespołu |
| Zadania: edycja, przenoszenie | wszystkie | swoich zespołów | swoje (autor lub przypisany) |
| Zadania: usuwanie | wszystkie | swoich zespołów | nie |
| Projekty | wszystkie | swoich zespołów | nie |
| Zespoły, ludzie, słowniki | tak | nie | nie |
| Komentarze | tak | tak | tak |

## Model danych

```mermaid
erDiagram
    Worker }o--o| Team : "członek"
    Team |o--o| Worker : "lider"
    Worker }o--o| Position : ""
    Project }o--o| Team : ""
    Task }o--o| Project : ""
    Task }o--|| TaskType : ""
    Task }o--o{ Worker : "przypisani"
    Task }o--o{ Label : ""
    Task }o--o| Worker : "autor"
    TaskComment }o--|| Task : ""
    TaskComment }o--|| Worker : "autor"
    Attachment }o--|| Task : ""
    Activity }o--|| Task : ""
    Activity }o--o| Worker : "kto"
    Notification }o--|| Worker : "odbiorca"
    Notification }o--o| Task : ""

    Worker { string username string role "admin, lead, member" }
    Team { string name }
    Project { string name string status date start_date date deadline }
    Task { string name string status int priority date deadline int board_order datetime completed_at }
    Label { string name string color }
    Activity { string verb json changes datetime created_at }
    Notification { string kind string message string dedupe_key datetime read_at }
```

## Stack

Python 3.13, Django 5.2 LTS, PostgreSQL 17, Django REST Framework, drf-spectacular,
django-filter, Celery + Redis, HTMX 2, Tailwind CSS 4, SortableJS, Chart.js, gunicorn,
WhiteNoise, pytest + factory-boy, ruff, Playwright (zrzuty), Docker, Helm, k3s,
GitHub Actions, GHCR.

## Uruchomienie lokalne

### Docker Compose

```bash
docker compose up --build        # http://localhost:8000 (WEB_PORT=18000, jeśli port zajęty)
```

Startuje Postgres, Redis, aplikację (migracje i dane demo), worker i beat Celery. Na stronie
startowej kliknij „Wypróbuj demo”.

### Bez Dockera (Git Bash na Windows)

```bash
python -m venv venv && source venv/Scripts/activate      # Linux/macOS: venv/bin/activate
pip install -r requirements-dev.txt
npm ci && npm run build                                   # CSS (Tailwind) do static/css/app.css
cp .env.example .env                                      # DEBUG=1, SQLite, Celery w trybie eager
python manage.py migrate && python manage.py seed_demo
python manage.py runserver
```

`npm run dev` przebudowuje CSS na bieżąco. Bez Redisa ustaw `CELERY_TASK_ALWAYS_EAGER=1`:
zadania wykonają się w procesie aplikacji.

### Testy i jakość kodu

```bash
pytest --cov                      # 169 testów, pokrycie ~97% (próg w CI: 90%)
ruff check . && ruff format --check .
python manage.py makemigrations --check --dry-run
```

CI (GitHub Actions) uruchamia lint, testy na PostgreSQL, sprawdzenie schematu OpenAPI,
`helm lint` z kubeconform i smoke test obrazu (system plików tylko do odczytu, użytkownik
10001, migracje, seed). Push do `main` publikuje obraz w GHCR.

## Wdrożenie

Helm chart `deploy/helm/task-manager`: web, worker i beat Celery, Job migracji na każdą
rewizję, PVC na załączniki, Ingress z certyfikatem Let's Encrypt, limity zasobów, kontenery
bez roota z systemem plików tylko do odczytu. Krok po kroku: [docs/deploy.md](docs/deploy.md).

## Decyzje techniczne

- **Ulepszanie zamiast przepisywania.** Projekt zaczął się jako prosta aplikacja z kursu
  (wersja 1.0: zadania, pracownicy, Bootstrap). Modele, adresy i oryginalne testy zostały;
  zmiany schematu weszły migracjami danych z funkcjami odwrotnymi (np. `is_completed` →
  `status`, priorytet z tekstu na liczbę, grupa „Manager” → rola lidera). Stare adresy
  przekierowują na nowe.
- **HTMX zamiast SPA.** Serwer renderuje HTML, HTMX podmienia fragmenty (filtry, komentarze,
  Kanban, dzwonek). Jeden język szablonów, brak osobnego frontendu do budowania i wdrażania,
  uprawnienia sprawdzane w jednym miejscu. Formularze działają też bez JavaScriptu.
- **Tailwind bez CDN.** CSS budowany w osobnym etapie Dockerfile (Node tylko przy budowaniu),
  biblioteki JS skopiowane do `static/vendor`. Dzięki temu CSP może zezwalać tylko na
  skrypty z własnej domeny (`script-src 'self'`), bo w szablonach nie ma inline JS.
- **Warstwa usług i jedna definicja uprawnień.** Historia zmian i powiadomienia powstają
  w `services.py`, nie w sygnałach: jawne wywołanie łatwiej testować i nie odpala się przy
  imporcie danych. API i widoki HTML korzystają z tych samych funkcji.
- **N+1 pod kontrolą testów.** Każda lista ma test, że liczba zapytań nie rośnie z liczbą
  wierszy (`test_queries.py`, także dla API). Licznik komentarzy to adnotacja `Count`, nie
  zapytanie na wiersz; przy agregacjach po relacjach M2M liczę `distinct`.
- **Przypomnienia bez duplikatów.** Zadanie Celery działa co godzinę i jest idempotentne:
  powiadomienie ma `dedupe_key` (rodzaj, zadanie, termin) z unikalnym indeksem warunkowym,
  więc ponowne uruchomienie albo dwa równoległe nic nie dublują. Zmiana terminu to nowy klucz.
- **Celery w testach w trybie eager.** Testy nie potrzebują Redisa; prawdziwą kolejkę
  sprawdza docker-compose.
- **Wspólna infrastruktura.** Na serwerze działa kilka aplikacji: każda ma własną bazę i rolę
  we wspólnym Postgresie i własny numer bazy we wspólnym Redisie. Migracje to Job na każdą
  rewizję (nie hook Helma), a pody czekają na nie w init container.
- **Demo bez haseł.** Konta demo mają nieużywalne hasła; „Wypróbuj demo” to POST z CSRF,
  który loguje na konto lidera. Pierwsze kliknięcie po świeżym wdrożeniu samo ładuje dane.
  Celery beat co noc przywraca firmę demo.
- **Kolory wykresów sprawdzone, nie na oko.** Priorytet to skala porządkowa, więc jeden odcień
  od jasnego do ciemnego, osobno dobrany dla trybu ciemnego i sprawdzony walidatorem pod kątem
  kontrastu i daltonizmu.

## Przygotowanie do rozmowy

Pytania rekrutacyjne o ten projekt z odpowiedziami: [docs/interview.md](docs/interview.md).

## Licencja

MIT
