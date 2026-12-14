import sqlite3
import os
import hashlib
import pandas as pd
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(__file__), 'data', 'inwentaryzacja.db')

DEFAULT_GLOSSARY = [
    ("band", "zawias", "DE->PL"),
    ("eckband", "zawias górny / narożny", "DE->PL"),
    ("oberband", "zawias górny", "DE->PL"),
    ("ecklager", "zawias dolny / narożnik", "DE->PL"),
    ("lager", "łożysko / gniazdo zawiasu", "DE->PL"),
    ("bandseite", "strona zawiasowa", "DE->PL"),
    ("schere", "nożyce / rozwórka", "DE->PL"),
    ("scherenlager", "wspornik rozwórki / nożyc", "DE->PL"),
    ("getriebe", "zasuwnica", "DE->PL"),
    ("mittelverschluss", "zasuwnica środkowa / rygiel środkowy", "DE->PL"),
    ("eckumlenkung", "narożnik / przekładnia narożna", "DE->PL"),
    ("schliessblech", "zaczep", "DE->PL"),
    ("schließblech", "zaczep", "DE->PL"),
    ("sicherheitsschliessblech", "zaczep antywyważeniowy", "DE->PL"),
    ("kippschliessblech", "zaczep uchyłu", "DE->PL"),
    ("fluegel", "skrzydło", "DE->PL"),
    ("flügel", "skrzydło", "DE->PL"),
    ("fluegelheber", "podnośnik skrzydła", "DE->PL"),
    ("flügelheber", "podnośnik skrzydła", "DE->PL"),
    ("fehlbedienungssperre", "blokada błędnego położenia klamki", "DE->PL"),
    ("rahmen", "ościeżnica / rama", "DE->PL"),
    ("blendrahmen", "ościeżnica", "DE->PL"),
    ("pfosten", "słupek", "DE->PL"),
    ("stulp", "listwa przymykowa / słupek ruchomy / listwa czołowa", "DE->PL"),
    ("stulpgetriebe", "zasuwnica słupka ruchomego", "DE->PL"),
    ("dichtung", "uszczelka", "DE->PL"),
    ("mitteldichtung", "uszczelka środkowa", "DE->PL"),
    ("anschlagdichtung", "uszczelka przylgowa", "DE->PL"),
    ("verglasungsdichtung", "uszczelka przyszybowa", "DE->PL"),
    ("kappe", "osłonka / zaślepka", "DE->PL"),
    ("abdeckkappe", "osłonka / zaślepka", "DE->PL"),
    ("druecker", "klamka", "DE->PL"),
    ("drücker", "klamka", "DE->PL"),
    ("fenstergriff", "klamka okienna", "DE->PL"),
    ("tuerdruecker", "klamka drzwiowa", "DE->PL"),
    ("türdrücker", "klamka drzwiowa", "DE->PL"),
    ("rosette", "rozeta / szyldzik", "DE->PL"),
    ("schild", "szyld", "DE->PL"),
    ("schloss", "zamek", "DE->PL"),
    ("einsteckschloss", "zamek wpuszczany", "DE->PL"),
    ("mehrfachverriegelung", "zasuwnica wielopunktowa / zamek listwowy", "DE->PL"),
    ("tuerband", "zawias drzwiowy", "DE->PL"),
    ("türband", "zawias drzwiowy", "DE->PL"),
    ("rollentuerband", "zawias rolkowy", "DE->PL"),
    ("tuerschliesser", "samozamykacz", "DE->PL"),
    ("türschließer", "samozamykacz", "DE->PL"),
    ("gleitschiene", "szyna ślizgowa", "DE->PL"),
    ("gestaenge", "ramię / cięgno", "DE->PL"),
    ("gestänge", "ramię / cięgno", "DE->PL"),
    ("profilzylinder", "wkładka bębenkowa", "DE->PL"),
    ("zylinder", "wkładka", "DE->PL"),
    ("schwelle", "próg", "DE->PL"),
    ("bodenschwelle", "próg podłogowy", "DE->PL"),
    ("wetterschenkel", "okapnik", "DE->PL"),
    ("glasleiste", "listwa przyszybowa", "DE->PL"),
    ("klotz", "podkładka szklarska", "DE->PL"),
    ("verglasungsklotz", "podkładka szklarska", "DE->PL"),
    ("dornmass", "dormas", "DE->PL"),
    ("dornmaß", "dormas", "DE->PL"),
    ("entfernung", "rozstaw", "DE->PL"),
    ("stulpbreite", "szerokość listwy czołowej", "DE->PL"),
    ("bolzen", "trzpień / sworzeń / rygiel", "DE->PL"),
    ("zapfen", "rolka ryglująca / grzybek", "DE->PL"),
    ("schraube", "wkręt / śruba", "DE->PL"),
    ("bohrlehre", "szablon wiertarski", "DE->PL"),
    ("lehre", "szablon / przymiar", "DE->PL"),
    ("links", "lewy", "DE->PL"),
    ("rechts", "prawy", "DE->PL"),
    ("weiss", "biały", "DE->PL"),
    ("weiß", "biały", "DE->PL"),
    ("braun", "brązowy", "DE->PL"),
    ("silber", "srebrny", "DE->PL"),
    ("anthrazit", "antracyt", "DE->PL"),
    ("schwarz", "czarny", "DE->PL"),
    ("edelstahl", "stal nierdzewna / inox", "DE->PL"),
    ("verzinkt", "ocynkowany", "DE->PL"),
    ("os", "osłonka", "SKRÓT"),
    ("osl", "osłonka", "SKRÓT"),
    ("zasl", "zaślepka", "SKRÓT"),
    ("zaw", "zawias", "SKRÓT"),
    ("zacz", "zaczep", "SKRÓT"),
    ("zas", "zasuwnica", "SKRÓT"),
    ("nar", "narożnik", "SKRÓT"),
    ("rozw", "rozwórka / nożyce", "SKRÓT"),
    ("usz", "uszczelka", "SKRÓT"),
    ("kl", "klamka", "SKRÓT"),
    ("wkl", "wkładka", "SKRÓT"),
    ("zam", "zamek", "SKRÓT"),
    ("podk", "podkładka", "SKRÓT"),
    ("list", "listwa", "SKRÓT"),
    ("prof", "profil", "SKRÓT"),
    ("osc", "ościeżnica", "SKRÓT"),
    ("skrz", "skrzydło", "SKRÓT"),
    ("slup", "słupek", "SKRÓT"),
    ("samoz", "samozamykacz", "SKRÓT"),
    ("el", "elektrozaczep / element", "SKRÓT"),
    ("antr", "antracyt", "SKRÓT"),
    ("ant", "antracyt", "SKRÓT"),
    ("br", "brązowy", "SKRÓT"),
    ("b", "biały", "SKRÓT"),
    ("cz", "czarny", "SKRÓT"),
    ("sr", "srebrny", "SKRÓT"),
    ("ev1", "srebrny anoda", "SKRÓT"),
    ("f1", "srebrny", "SKRÓT"),
    ("f4", "brąz", "SKRÓT"),
    ("f9", "stal / tytan", "SKRÓT"),
    ("oc", "ocynk", "SKRÓT"),
    ("nierdz", "stal nierdzewna", "SKRÓT"),
    ("l", "lewy", "SKRÓT"),
    ("p", "prawy", "SKRÓT"),
    ("uniw", "uniwersalny", "SKRÓT"),
    ("kpl", "komplet", "SKRÓT"),
]


def hash_password(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def get_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    return conn


def init_db():
    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        role TEXT NOT NULL CHECK(role IN ('employee', 'admin')),
        password_hash TEXT,
        active INTEGER DEFAULT 1
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS products (
        kod TEXT PRIMARY KEY,
        nazwa TEXT NOT NULL,
        jm_podstawowa TEXT NOT NULL,
        stan_biezacy REAL DEFAULT 0,
        nr_katalogowy TEXT,
        kod_ean TEXT,
        kod_dostawcy TEXT,
        kod_producenta TEXT,
        dostawca TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS product_units (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        kod_towaru TEXT NOT NULL,
        jmz TEXT NOT NULL,
        przelicznik REAL NOT NULL,
        is_default INTEGER DEFAULT 0,
        FOREIGN KEY (kod_towaru) REFERENCES products(kod),
        UNIQUE(kod_towaru, jmz)
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS product_eans (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        kod_towaru TEXT NOT NULL,
        ean TEXT NOT NULL,
        jm_dla_ean TEXT,
        FOREIGN KEY (kod_towaru) REFERENCES products(kod)
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS inventory_entries (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        kod_towaru TEXT NOT NULL,
        miejsce TEXT DEFAULT '',
        ilosc_wpisana REAL NOT NULL,
        jednostka TEXT NOT NULL,
        przelicznik REAL NOT NULL,
        ilosc_podstawowa REAL NOT NULL,
        ilosc_pierwotna REAL,
        uzytkownik TEXT NOT NULL,
        uwagi TEXT,
        created_at TEXT NOT NULL,
        edited INTEGER DEFAULT 0,
        edited_at TEXT,
        edited_by TEXT,
        FOREIGN KEY (kod_towaru) REFERENCES products(kod)
    )
    """)

    # Bezpieczna migracja kolumn dla istniejącej bazy z archiwum
    existing_cols = {row[1] for row in cur.execute("PRAGMA table_info(inventory_entries)").fetchall()}
    migrations = [
        ("miejsce", "TEXT DEFAULT ''"),
        ("ilosc_pierwotna", "REAL"),
        ("edited", "INTEGER DEFAULT 0"),
        ("edited_at", "TEXT"),
        ("edited_by", "TEXT"),
    ]
    for col_name, col_def in migrations:
        if col_name not in existing_cols:
            cur.execute(f"ALTER TABLE inventory_entries ADD COLUMN {col_name} {col_def}")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS import_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        typ TEXT NOT NULL,
        nazwa_pliku TEXT NOT NULL,
        liczba_rekordow INTEGER NOT NULL,
        uzytkownik TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS glossary_terms (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        source_term TEXT NOT NULL,
        target_term TEXT NOT NULL,
        category TEXT DEFAULT 'DE->PL',
        UNIQUE(source_term, target_term)
    )
    """)

    # Domyślni użytkownicy: Ewelinka (pracownik bez hasła) oraz Administrator (hasło testowe: admin123)
    cur.execute(
        "INSERT OR IGNORE INTO users (username, role, password_hash, active) VALUES (?, ?, ?, 1)",
        ("Ewelinka", "employee", None),
    )
    cur.execute(
        "INSERT OR IGNORE INTO users (username, role, password_hash, active) VALUES (?, ?, ?, 1)",
        ("Administrator", "admin", hash_password("admin123")),
    )

    cur.execute("SELECT COUNT(*) FROM glossary_terms")
    if cur.fetchone()[0] == 0:
        cur.executemany(
            "INSERT OR IGNORE INTO glossary_terms (source_term, target_term, category) VALUES (?, ?, ?)",
            DEFAULT_GLOSSARY
        )

    conn.commit()
    conn.close()


def clean_code(val):
    if pd.isna(val):
        return ""
    s = str(val).strip()
    if s.startswith("'"):
        s = s[1:].strip()
    if s.endswith(".0"):
        s = s[:-2]
    return s


def import_stany_xlsx(filepath, admin_user="Administrator"):
    xls = pd.ExcelFile(filepath)
    sheet = 'Dane' if 'Dane' in xls.sheet_names else xls.sheet_names[0]
    df = pd.read_excel(filepath, sheet_name=sheet)

    conn = get_db()
    cur = conn.cursor()

    count = 0
    for _, row in df.iterrows():
        kod = clean_code(row.get('Kod'))
        if not kod:
            continue
        nazwa = str(row.get('Nazwa', '')).strip() if pd.notna(row.get('Nazwa')) else ''
        jm = str(row.get('Jm', 'SZT')).strip() if pd.notna(row.get('Jm')) else 'SZT'
        try:
            stan = float(row.get('Stan bieżący', 0)) if pd.notna(row.get('Stan bieżący')) else 0.0
        except (ValueError, TypeError):
            stan = 0.0

        nr_kat = clean_code(row.get('Numer katalogowy'))
        ean = clean_code(row.get('Kod EAN'))
        kod_dost = clean_code(row.get('Kod u dostawcy'))

        cur.execute("""
        INSERT INTO products (kod, nazwa, jm_podstawowa, stan_biezacy, nr_katalogowy, kod_ean, kod_dostawcy)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(kod) DO UPDATE SET
            nazwa = COALESCE(NULLIF(excluded.nazwa, ''), products.nazwa),
            jm_podstawowa = COALESCE(NULLIF(excluded.jm_podstawowa, ''), products.jm_podstawowa),
            stan_biezacy = excluded.stan_biezacy,
            nr_katalogowy = COALESCE(NULLIF(excluded.nr_katalogowy, ''), products.nr_katalogowy),
            kod_ean = COALESCE(NULLIF(excluded.kod_ean, ''), products.kod_ean),
            kod_dostawcy = COALESCE(NULLIF(excluded.kod_dostawcy, ''), products.kod_dostawcy)
        """, (kod, nazwa, jm, stan, nr_kat, ean, kod_dost))

        cur.execute("""
        INSERT INTO product_units (kod_towaru, jmz, przelicznik, is_default)
        VALUES (?, ?, 1.0, 1)
        ON CONFLICT(kod_towaru, jmz) DO UPDATE SET przelicznik = 1.0, is_default = 1
        """, (kod, jm))

        count += 1

    cur.execute("""
    INSERT INTO import_logs (typ, nazwa_pliku, liczba_rekordow, uzytkownik, created_at)
    VALUES (?, ?, ?, ?, ?)
    """, ('STANY_MAGAZYNOWE', os.path.basename(filepath), count, admin_user, datetime.now().strftime('%Y-%m-%d %H:%M:%S')))

    conn.commit()
    conn.close()
    return count


def import_cennik_xls(filepath, admin_user="Administrator"):
    xls = pd.ExcelFile(filepath)
    conn = get_db()
    cur = conn.cursor()

    count_cennik = 0
    count_units = 0

    if 'Cennik' in xls.sheet_names:
        df_c = pd.read_excel(filepath, sheet_name='Cennik')
        for _, row in df_c.iterrows():
            kod = clean_code(row.get('Kod'))
            if not kod:
                continue
            nazwa = str(row.get('Nazwa', '')).strip() if pd.notna(row.get('Nazwa')) else ''
            jm = str(row.get('JM', 'SZT')).strip() if pd.notna(row.get('JM')) else 'SZT'
            nr_kat = clean_code(row.get('NumerKatalogowy'))
            ean = clean_code(row.get('EAN'))
            kod_dost = clean_code(row.get('Kod u dostawcy'))
            kod_prod = clean_code(row.get('Kod producenta'))
            dostawca = str(row.get('Dostawca', '')).strip() if pd.notna(row.get('Dostawca')) else ''

            cur.execute("""
            INSERT INTO products (kod, nazwa, jm_podstawowa, stan_biezacy, nr_katalogowy, kod_ean, kod_dostawcy, kod_producenta, dostawca)
            VALUES (?, ?, ?, 0, ?, ?, ?, ?, ?)
            ON CONFLICT(kod) DO UPDATE SET
                nazwa = COALESCE(NULLIF(excluded.nazwa, ''), products.nazwa),
                jm_podstawowa = COALESCE(NULLIF(excluded.jm_podstawowa, ''), products.jm_podstawowa),
                nr_katalogowy = COALESCE(NULLIF(excluded.nr_katalogowy, ''), products.nr_katalogowy),
                kod_ean = COALESCE(NULLIF(excluded.kod_ean, ''), products.kod_ean),
                kod_dostawcy = COALESCE(NULLIF(excluded.kod_dostawcy, ''), products.kod_dostawcy),
                kod_producenta = COALESCE(NULLIF(excluded.kod_producenta, ''), products.kod_producenta),
                dostawca = COALESCE(NULLIF(excluded.dostawca, ''), products.dostawca)
            """, (kod, nazwa, jm, nr_kat, ean, kod_dost, kod_prod, dostawca))

            cur.execute("""
            INSERT INTO product_units (kod_towaru, jmz, przelicznik, is_default)
            VALUES (?, ?, 1.0, 1)
            ON CONFLICT(kod_towaru, jmz) DO NOTHING
            """, (kod, jm))

            jmz = str(row.get('JmZ', '')).strip() if pd.notna(row.get('JmZ')) else ''
            if jmz:
                try:
                    przel = float(row.get('Przelicznik_JmJmZ', 1.0)) if pd.notna(row.get('Przelicznik_JmJmZ')) else 1.0
                except (ValueError, TypeError):
                    przel = 1.0
                if przel > 0:
                    cur.execute("""
                    INSERT INTO product_units (kod_towaru, jmz, przelicznik, is_default)
                    VALUES (?, ?, ?, 0)
                    ON CONFLICT(kod_towaru, jmz) DO UPDATE SET przelicznik = excluded.przelicznik
                    """, (kod, jmz, przel))
                    count_units += 1
            count_cennik += 1

    if 'JednostkiMiary' in xls.sheet_names:
        df_jm = pd.read_excel(filepath, sheet_name='JednostkiMiary')
        for _, row in df_jm.iterrows():
            kod = clean_code(row.get('KodTowaru'))
            jmz = str(row.get('JMZ', '')).strip() if pd.notna(row.get('JMZ')) else ''
            if not kod or not jmz:
                continue
            try:
                licznik = float(row.get('PrzelicznikL', 1.0)) if pd.notna(row.get('PrzelicznikL')) else 1.0
                mianownik = float(row.get('PrzelicznikM', 1.0)) if pd.notna(row.get('PrzelicznikM')) else 1.0
                przel = licznik / mianownik if mianownik != 0 else licznik
            except (ValueError, TypeError):
                przel = 1.0

            if przel > 0:
                cur.execute("SELECT kod FROM products WHERE kod = ?", (kod,))
                if cur.fetchone():
                    cur.execute("""
                    INSERT INTO product_units (kod_towaru, jmz, przelicznik, is_default)
                    VALUES (?, ?, ?, 0)
                    ON CONFLICT(kod_towaru, jmz) DO UPDATE SET przelicznik = excluded.przelicznik
                    """, (kod, jmz, przel))
                    count_units += 1

    if 'KodyKreskowe' in xls.sheet_names:
        df_ean = pd.read_excel(filepath, sheet_name='KodyKreskowe')
        cur.execute("DELETE FROM product_eans")
        for _, row in df_ean.iterrows():
            kod = clean_code(row.get('KodTowaru'))
            ean = clean_code(row.get('Ean'))
            jm_ean = str(row.get('JmDlaEan', '')).strip() if pd.notna(row.get('JmDlaEan')) else ''
            if kod and ean:
                cur.execute("""
                INSERT INTO product_eans (kod_towaru, ean, jm_dla_ean)
                VALUES (?, ?, ?)
                """, (kod, ean, jm_ean))

    cur.execute("""
    INSERT INTO import_logs (typ, nazwa_pliku, liczba_rekordow, uzytkownik, created_at)
    VALUES (?, ?, ?, ?, ?)
    """, ('CENNIK_I_JEDNOSTKI', os.path.basename(filepath), count_cennik, admin_user, datetime.now().strftime('%Y-%m-%d %H:%M:%S')))

    conn.commit()
    conn.close()
    return count_cennik, count_units
