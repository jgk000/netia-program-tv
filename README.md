# Netia GO — generator programu TV dla pakietu L

Projekt generuje lokalny, statyczny plik HTML z programem telewizyjnym na dziś, jutro i siedem poprzednich dni. Dane są pobierane z publicznego API używanego przez [go.netia.pl](https://go.netia.pl/); logowanie nie jest wymagane.

## Uruchomienie

Najprościej:

```powershell
python generate_program.py
```

albo przez `uv`:

```powershell
uv run e015-netia
```

Domyślnie powstaje plik `program_tv.html` w katalogu projektu.

## Opcje

```powershell
python generate_program.py --output raport.html --workers 8
python generate_program.py --zakres katalog
python generate_program.py --data 2026-12-17
```

- `--zakres pelny` (domyślne): traktuje pakiet L jako pełny pakiet telewizyjny dziedziczący kanały XS, S, M i L.
- `--zakres katalog`: używa wyłącznie kanałów widocznych w samym `Katalogu L` Netia GO.
- `--data RRRR-MM-DD`: zmienia dzień bazowy zestawienia; drugi dzień to kolejna doba, a zakładki archiwalne obejmują siedem dni wstecz.
- `--workers`: liczba równoległych pobrań ramówki. API wymaga osobnego zapytania dla każdego kanału i dnia.
- `--kanaly PLIK` (domyślnie `channels.json`): migawka listy kanałów. Gdy API zwróci pełną listę, plik jest aktualizowany; gdy zwróci listę wyraźnie krótszą (poniżej 80% migawki), generator używa migawki.
- `--min-kanalow N` (domyślnie 50): poniżej tej liczby kanałów generator kończy się błędem, więc niepełna strona nie zostanie opublikowana.

Wygenerowany HTML zawiera zakładki `Dziś`/`Jutro` oraz siedem zakładek archiwalnych z poprzednich dni, wyszukiwarkę, podział na kanały, grupy tematyczne (sport, wiadomości, filmy i seriale, dzieci, dokument, lifestyle, muzykę itd.) oraz filtr pory dnia: cały dzień, rano 06:00–12:00, popołudnie 12:00–18:00, wieczór 18:00–24:00 i noc 00:00–06:00. Kliknięcie nazwy kanału otwiera go w nowej karcie Netia GO z włączonym `autoplay`.

Zakładki archiwalne pokazują wyłącznie audycje oznaczone przez API jako Catch Up (kanały i grupy bez takich audycji są pomijane). Kliknięcie tytułu audycji archiwalnej otwiera powtórkę na `go.netia.pl` (Ctrl+klik — w nowej karcie); odtwarzanie może wymagać logowania i odpowiednich uprawnień abonamentowych.

## Publikacja na GitHub Pages

Repozytorium zawiera workflow `.github/workflows/pages.yml` (`Publish TV guide`), który generuje stronę i publikuje ją na GitHub Pages.

- Na planie GitHub Free publikacja z GitHub Pages wymaga **publicznego** repozytorium.
- Po wypchnięciu kodu na GitHub wybierz w repozytorium **Settings → Pages → Build and deployment → Source → GitHub Actions**.
- Następnie uruchom pierwsze wydanie ręcznie: **Actions → Publish TV guide → Run workflow** (na domyślnej gałęzi). Pierwsze uruchomienie w chmurze zweryfikuje też dostępność publicznego API Netia GO.
- Adres strony jest pokazywany przez krok wdrożenia (deployment) w przebiegu workflow.
- Workflow jest też zaplanowany na **04:17 według strefy Europe/Warsaw**. GitHub może opóźniać zaplanowane uruchomienia, a harmonogram jest wyłączany po 60 dniach braku aktywności w repozytorium.
- Generator zapisuje wynik jako `_site/index.html`, który trafia na Pages bez commitowania pliku HTML do repozytorium (`program_tv.html` jest w `.gitignore`).
- Z serwerów GitHuba API Netia GO zwraca tylko kilka kanałów na liście, choć ramówki pozostałych kanałów są dostępne. Dlatego workflow korzysta z migawki `channels.json` zapisanej w repozytorium. Po zmianach w ofercie Netii uruchom generator lokalnie i wypchnij zaktualizowany `channels.json`.
- Workflow `Diagnose Netia channel list` (uruchamiany ręcznie) pokazuje, co API zwraca z chmury, bez publikowania strony.

## Uwagi

To zestawienie nie jest oficjalną stroną Netii. Publiczne API może zmienić strukturę lub ograniczyć dostęp. Godziny są prezentowane w strefie `Europe/Warsaw`.
