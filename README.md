# Inwentaryzacja Magazynowa — Comarch ERP Optima (Wersja Zintegrowana)

Aplikacja webowa (Flask + SQLite w trybie WAL) łącząca pełną bazę towarową z Comarch ERP Optima (22 802 kartotek, przeliczniki jednostek pomocniczych, kody EAN, słownik tłumaczeń DE→PL i skrótów) z wielostanowiskowym arkuszem spisu i kontrolą uprawnień.

## Uruchomienie
1. Zainstaluj wymagane biblioteki (jeśli nie korzystasz z własnego środowiska):
   ```bash
   pip install -r requirements.txt
   ```
2. Uruchom serwer aplikacji:
   ```bash
   python app.py
   ```
3. Otwórz w przeglądarce: `http://localhost:5001` (lub z innego komputera w sieci lokalnej pod adresem IP serwera na porcie `5001`).
