# Pytania rekrutacyjne o IT Company Task Manager

Pytania, które mogą paść na rozmowie o ten projekt, z odpowiedziami opartymi na kodzie.
Odnośniki prowadzą do plików, które warto mieć otwarte przy omawianiu.

## Projekt i architektura

### 1. Opowiedz w dwóch minutach, co to za projekt.
- **Menedżer zadań dla firmy IT:** projekty i zespoły, Kanban, terminy, priorytety,
  komentarze, załączniki, historia zmian, dashboard, powiadomienia, REST API.
- **Punkt wyjścia:** prosta aplikacja z kursu (zadania, pracownicy, Bootstrap). Rozwinąłem ją
  etapami, bez przepisywania: najpierw jakość (testy, CI, N+1, konfiguracja, Docker), potem
  funkcje, nowy wygląd i wdrożenie.
- **Produkcja:** k3s na VPS, Helm, wspólny Postgres i Redis z innymi moimi aplikacjami,
  HTTPS z Let's Encrypt, obraz w GHCR budowany przez CI.

### 2. Dlaczego ulepszałeś istniejący kod, zamiast zacząć od nowa?
- W pracy prawie zawsze rozwija się istniejący system, więc chciałem pokazać, że umiem to
  zrobić bezpiecznie.
- **Konkretnie:** oryginalne testy zostały (`catalog/tests/test_legacy.py`), stare adresy
  przekierowują na nowe, a zmiany schematu weszły migracjami danych z funkcjami odwrotnymi.
- Po drodze znalazłem i naprawiłem błędy z wersji 1.0, każdy z testem regresji
  (`test_regressions.py`): `NameError` po dodaniu komentarza, sortowanie po dowolnym polu
  z adresu (`?sort=assignees__password` działało), priorytet sortowany alfabetycznie,
  baza SQLite w repozytorium przez literówkę w `.gitignore`.

### 3. Jak wygląda architektura?
- **Jeden obraz, cztery procesy:** web (gunicorn), Celery worker, Celery beat i Job migracji.
- **Warstwy w aplikacji:** widoki (HTML i API) → `catalog/services.py` (zmiany zadań, historia,
  powiadomienia) → modele. Uprawnienia w `catalog/permissions.py`, filtry w
  `catalog/filters.py`; jedno i drugie współdzielą widoki HTML i API.
- **Asynchronicznie:** przypomnienia o terminach, czyszczenie starych powiadomień i nocny
  reset demo w Celery z Redisem.

### 4. Dlaczego HTMX, a nie React?
- **Mniej ruchomych części:** jeden język szablonów, brak osobnego builda i wdrożenia
  frontendu, brak duplikowania walidacji i uprawnień po stronie klienta.
- **Wystarcza do tej interakcji:** filtry na żywo (`hx-get` + `hx-push-url`), komentarze,
  załączniki, dzwonek odpytywany co 30 s, Kanban (SortableJS przesuwa kartę, HTMX wysyła
  kolejność kolumny).
- **Formularze działają bez JS:** mają zwykłe `action`; HTMX tylko podmienia fragment.
- Kiedy wybrałbym React: rozbudowany stan po stronie klienta, praca offline, edycja
  współdzielona w czasie rzeczywistym.

## Django i baza danych

### 5. Jak wykrywasz i zapobiegasz N+1?
- **Test na każdą listę** (`catalog/tests/test_queries.py`): liczy zapytania dla 1 i dla 16
  wierszy i wymaga tej samej liczby. Obejmuje dashboard, listy, szczegóły, tablicę,
  powiadomienia i listę zadań w API.
- **W kodzie:** `task_queryset()` w `catalog/views/tasks.py` robi `select_related` (projekt,
  zespół, typ) i `prefetch_related` (przypisani, etykiety), a liczbę komentarzy liczy
  adnotacją `Count`, nie osobnym zapytaniem na wiersz.
- **Uprawnienia bez zapytań:** `can_edit_task` sprawdza przypisanych przez
  `task.assignees.all()`, czyli korzysta z prefetchu zamiast `filter().exists()`.

### 6. Jaki błąd złapałeś przy agregacjach?
- Liczniki na dashboardzie były zawyżone: filtr `assignees=user` w `aggregate` robi JOIN do
  tabeli M2M, więc zadanie z trzema przypisanymi liczyło się trzy razy.
- Naprawa: `Count("pk", distinct=True)` i test z zadaniem przypisanym do kilku osób
  (`test_dashboard.py::test_kpis_are_not_inflated_by_assignee_joins`).
- Podobnie `annotate(Count(...))` z GROUP BY gubi `Meta.ordering`, więc sortowanie podaję
  jawnie (inaczej paginacja ostrzega o nieuporządkowanej liście).

### 7. Jak zmieniłeś schemat, nie tracąc danych?
- **`is_completed` → `status`:** migracja dodaje pole, `RunPython` przepisuje wartości
  (`True` → `done`), dopiero potem usuwa stare pole. Funkcja odwrotna przepisuje z powrotem.
- **Priorytet z tekstu na liczbę** (`IntegerChoices`), żeby sortował się Low < Urgent:
  nowa kolumna, przepisanie, zamiana nazw.
- **Grupa „Manager” → rola lidera**, superużytkownik → administrator.
- Migracje danych mają własne testy (`test_migrations.py`) z `MigrationExecutor`: cofnięcie
  do stanu sprzed migracji, wstawienie danych, migracja w przód, sprawdzenie.

### 8. Jak działa zapisywanie kolejności na tablicy Kanban?
- Zadanie ma `board_order`. Po upuszczeniu karty frontend wysyła status i listę id kolumny
  docelowej od góry do dołu.
- `services.move_task` zmienia status (wpis w historii i powiadomienie tylko wtedy, gdy status
  się zmienił), a kolejność zapisuje jednym `bulk_update`. Id spoza kolumny są ignorowane.
- Przed zapisem widok sprawdza `can_edit_task`. Przy 403 tablica przeładowuje się i karta
  wraca na miejsce.

### 9. Jak działa historia zmian?
- `services.snapshot` zapisuje stan śledzonych pól (z M2M) przed zmianą, `diff` porównuje
  go ze stanem po zapisie; `Activity.changes` to JSON `{pole: [stare, nowe]}`.
- **Pułapka:** walidacja ModelForm modyfikuje instancję jeszcze przed `save()`, więc migawkę
  biorę ze świeżej kopii z bazy, nie z obiektu formularza.
- Dlaczego nie sygnały: jawne wywołanie w usłudze jest widoczne w kodzie, łatwe do
  przetestowania i nie odpala się przy imporcie danych czy w migracjach.

## Uprawnienia i bezpieczeństwo

### 10. Jak zaimplementowałeś role?
- `Worker.role`: `admin`, `lead`, `member`; lider to też `Team.leader`.
- Reguły to zwykłe funkcje w `catalog/permissions.py` (`can_edit_task`, `can_create_task`,
  `can_delete_task`...). Korzystają z nich mixiny widoków, filtry szablonów (żeby nie
  pokazywać przycisków bez uprawnień) i klasy uprawnień DRF (`api/permissions.py`).
- Dzięki temu nie ma rozjazdu „w UI nie wolno, w API wolno”; testy API to sprawdzają.

### 11. Co zrobiłeś pod kątem bezpieczeństwa?
- **CSP:** `script-src 'self'` bez inline JS (biblioteki skopiowane do `static/vendor`,
  dane do wykresów przez `json_script`), plus `Permissions-Policy`, `X-Frame-Options: DENY`,
  `nosniff`, `Referrer-Policy`.
- **Sortowanie i filtry** z białej listy (`OrderingFilter`), nie surowe `order_by(request.GET)`.
- **Załączniki:** limit rozmiaru i rozszerzeń, pobieranie przez widok z logowaniem (nie
  publiczny katalog media), pliki usuwane z dysku po usunięciu rekordu.
- **Otwarte przekierowania:** `next` sprawdzany przez `url_has_allowed_host_and_scheme`.
- **Kontener:** UID 10001, system plików tylko do odczytu, `drop: [ALL]`, seccomp.
- **Sekrety** tylko w Secret Kubernetesa tworzonym ręcznie; w repozytorium jest
  `.env.example` bez wartości.

### 12. Jak działa logowanie demo i czy nie jest dziurą?
- POST z tokenem CSRF (nie GET, więc nie da się go wywołać obrazkiem czy linkiem).
- Konto demo ma nieużywalne hasło: zalogować się na nie można tylko przyciskiem.
- To zwykły lider zespołu, nie administrator: nie zarządza ludźmi i nie widzi panelu admina.
- Dane wracają co noc (Celery beat), `DEMO_ENABLED=0` wyłącza przycisk i reset.

## Celery i powiadomienia

### 13. Jak zapewniasz, że przypomnienie nie przyjdzie dwa razy?
- Zadanie `send_deadline_reminders` działa co godzinę i jest idempotentne.
- Każde przypomnienie ma `dedupe_key` (`rodzaj:id_zadania:termin`), a na
  `(recipient, dedupe_key)` jest unikalny indeks warunkowy (tylko dla niepustych kluczy).
- Przed wstawieniem odfiltrowuję tych, którzy już mają klucz; `bulk_create(ignore_conflicts=True)`
  zabezpiecza wyścig dwóch równoległych uruchomień.
- Zmiana terminu daje nowy klucz, więc nowe przypomnienie przyjdzie.

### 14. Dlaczego beat działa w jednej replice ze strategią Recreate?
- Dwie instancje beat wysłałyby każde zaplanowane zadanie dwa razy. `Recreate` gwarantuje, że
  przy aktualizacji stara instancja kończy się przed startem nowej.
- Stan harmonogramu jest w `/tmp` (emptyDir): po restarcie beat liczy następne terminy od
  nowa, co przy harmonogramie cron nie szkodzi. Idempotentne zadania i tak by to przetrwały.

### 15. Jak testujesz zadania Celery?
- W testach `CELERY_TASK_ALWAYS_EAGER`: `.delay()` wykonuje się od razu w procesie, bez Redisa.
- Testy sprawdzają logikę (kto dostaje, deduplikacja, zmiana terminu, czyszczenie tylko
  przeczytanych starszych niż 30 dni) i to, że harmonogram wskazuje zarejestrowane zadania.
- Prawdziwą kolejkę sprawdziłem z Redisem w kontenerze i workerem; docker-compose ma worker
  i beat.

## REST API

### 16. Jak zbudowałeś API?
- DRF z `ModelViewSet` dla zadań i projektów, akcje `move`, `comments`, `activity`,
  `read`, `read-all`; `/api/me/`.
- **Autoryzacja:** token (`POST /api/auth/token/`) albo sesja (Swagger po zalogowaniu).
- **Filtry:** ten sam `TaskFilter` co lista zadań w HTML.
- **Zapis przez warstwę usług:** `perform_create` i `perform_update` wołają
  `services.create_task` i `update_task`, więc API też zapisuje historię i wysyła powiadomienia.
- **Dokumentacja:** drf-spectacular, schemat walidowany w CI z `--fail-on-warn`.
- **Limity:** 60 żądań na godzinę anonimowo, 2000 na użytkownika; `NUM_PROXIES=1`, żeby
  limit liczył się per odwiedzający, a nie per Traefik.

## Testy, CI, wdrożenie

### 17. Jak wygląda testowanie?
- pytest-django + factory-boy, 169 testów, pokrycie ~97% (próg 90% w CI).
- Rodzaje: modele, usługi, uprawnienia, widoki (z HTMX), API, migracje danych, liczba zapytań,
  szablony, komendy.
- CI na PostgreSQL (nie SQLite), żeby złapać różnice baz.

### 18. Co robi CI?
- Lint (ruff, format, `makemigrations --check`, walidacja OpenAPI), testy z pokryciem,
  `helm lint` + kubeconform, budowanie obrazu i smoke test (system plików tylko do odczytu,
  UID 10001, migracje, seed, `/ready/`, strona startowa).
- Push do `main` publikuje `ghcr.io/...:sha-<commit>` i `latest`. Wdrażam tag `sha-`, żeby
  wiedzieć, który kod działa, i móc wrócić `helm rollback`.

### 19. Jak wdrażasz migracje?
- Job na każdą rewizję wydania (`migrate-<rewizja>`), nie hook Helma: hook `pre-install`
  uruchomiłby się, zanim powstanie ConfigMap z tego samego wydania.
- Web, worker i beat mają init container `wait_for_db --migrated`: startują dopiero, gdy
  schemat jest aktualny. Stare pody obsługują ruch do końca (`maxUnavailable: 0`).

### 20. Jakie problemy trafiłeś przy Dockerze?
- `collectstatic` z `CompressedManifestStaticFilesStorage` przerywał budowanie: Chart.js miał
  odwołanie do `.map`, którego nie kopiuję, a plik źródłowy Tailwinda (`@import "tailwindcss"`)
  był traktowany jak statyczny. Naprawa: usuwanie odwołań do map przy kopiowaniu bibliotek
  i usunięcie `static/src` przed `collectstatic`.
- Gunicorn na systemie plików tylko do odczytu: pliki pracowników w `/dev/shm`
  (`--worker-tmp-dir`).
- Sondy Kubernetesa łączą się po IP poda, którego nie ma w `ALLOWED_HOSTS`, więc `/health/`
  i `/ready/` obsługuje middleware przed walidacją hosta.

## Co dalej

### 21. Co byś dodał albo zmienił?
- Powiadomienia w czasie rzeczywistym (SSE albo WebSocket przez Django Channels) zamiast
  odpytywania co 30 s.
- Załączniki w object storage (S3) zamiast PVC, żeby web mógł mieć wiele replik na wielu węzłach.
- Testy end-to-end w Playwright w CI (przeciąganie na Kanbanie sprawdzałem ręcznie i skryptem).
- Uprawnienia per obiekt w zapytaniach (np. lista tylko zadań mojego zespołu), gdyby firma
  tego wymagała; teraz wszyscy widzą wszystko, a ograniczona jest edycja.
- Monitoring (Prometheus, metryki Celery) jak w JobRadar.
