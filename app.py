import os
import re
import csv
import io
import unicodedata
from datetime import datetime
from functools import wraps
from flask import (
    Flask, render_template, request, redirect, url_for,
    session, jsonify, Response, flash
)
from werkzeug.utils import secure_filename
from database import (
    init_db, get_db, hash_password,
    import_stany_xlsx, import_cennik_xls
)

app = Flask(__name__)
app.secret_key = 'inwentaryzacja-optima-integrated-secret-key'
UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), 'data', 'uploads')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

init_db()


def normalize_pl(text):
    """Normalizuje tekst: małe litery, niemieckie umlauty/ß oraz usunięcie polskich znaków diakrytycznych."""
    if not text:
        return ""
    s = str(text).lower().replace('ł', 'l').replace('ß', 'ss')
    return ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn')


def load_glossary_structures(cur):
    cur.execute("SELECT id, source_term, target_term, category FROM glossary_terms ORDER BY LENGTH(source_term) DESC")
    rows = cur.fetchall()
    src_to_pl = {}
    rules = []
    for r in rows:
        src_raw = r['source_term'].strip()
        tgt_raw = r['target_term'].strip()
        cat = r['category'] or 'DE->PL'
        src_n = normalize_pl(src_raw)
        tgt_n = normalize_pl(tgt_raw)
        if not src_n or not tgt_n:
            continue
        src_to_pl.setdefault(src_n, []).append(tgt_n)
        rules.append((src_n, tgt_raw, cat))
    return src_to_pl, rules


def expand_product_search_blob(raw_text, src_to_pl):
    norm = normalize_pl(raw_text)
    words = re.findall(r'[a-z0-9]+', norm)
    extra_parts = []
    for w in words:
        if w in src_to_pl:
            extra_parts.extend(src_to_pl[w])
        elif len(w) >= 6:
            for src_key, targets in src_to_pl.items():
                if len(src_key) >= 4 and src_key in w:
                    extra_parts.extend(targets)
    if extra_parts:
        return norm + " " + " ".join(set(extra_parts))
    return norm


def translate_product_name(nazwa, rules):
    if not nazwa:
        return ""
    norm_name = normalize_pl(nazwa)
    words = re.findall(r'[a-z0-9]+', norm_name)
    if not words:
        return ""

    translated_bits = []
    used_sources = set()
    rule_map = {}
    for src_n, tgt_raw, cat in rules:
        rule_map.setdefault(src_n, (tgt_raw, cat))

    for w in words:
        if w in rule_map and w not in used_sources:
            tgt_raw, _ = rule_map[w]
            if normalize_pl(tgt_raw) != w:
                translated_bits.append(f"{w.upper()} → {tgt_raw}")
                used_sources.add(w)
        elif len(w) >= 7:
            for src_n, tgt_raw, cat in rules:
                if cat == 'DE->PL' and len(src_n) >= 4 and src_n in w and src_n not in used_sources:
                    translated_bits.append(f"{w} → {tgt_raw}")
                    used_sources.add(src_n)
                    break

    return " | ".join(translated_bits[:5])


def autoload_initial_files():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM products")
    count = cur.fetchone()[0]
    conn.close()
    if count == 0:
        base_dir = os.path.dirname(__file__)
        stany_path = os.path.join(base_dir, 'stany magazynowe.xlsx')
        cennik_path = os.path.join(base_dir, 'cennik-inwe.xls')
        if os.path.exists(stany_path):
            import_stany_xlsx(stany_path, 'system_init')
        if os.path.exists(cennik_path):
            import_cennik_xls(cennik_path, 'system_init')


autoload_initial_files()


def is_admin_session() -> bool:
    return session.get('role') == 'admin'


def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'username' not in session:
            if request.path.startswith('/api/'):
                return jsonify({'error': 'Brak aktywnej sesji'}), 401
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return wrapper


def admin_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'username' not in session or not is_admin_session():
            flash('Dostęp tylko dla Administratora.', 'error')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return wrapper


@app.route('/', methods=['GET'])
@login_required
def index():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT username, role, (password_hash IS NOT NULL) AS requires_password FROM users WHERE active = 1 ORDER BY id ASC")
    users = [dict(u) for u in cur.fetchall()]
    conn.close()
    return render_template(
        'index.html',
        username=session['username'],
        role=session.get('role', 'employee'),
        is_admin=is_admin_session(),
        users=users
    )


@app.route('/login', methods=['GET', 'POST'])
def login():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, username, role, password_hash FROM users WHERE active = 1 ORDER BY id ASC")
    users_rows = [dict(u) for u in cur.fetchall()]

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')

        user = next((u for u in users_rows if u['username'] == username), None)
        if not user:
            conn.close()
            flash('Wybierz poprawnego użytkownika z listy.', 'error')
            return redirect(url_for('login'))

        if user['password_hash'] is not None:
            if not password or hash_password(password) != user['password_hash']:
                conn.close()
                flash(f'Nieprawidłowe hasło dla profilu: {username}.', 'error')
                return render_template('login.html', users=users_rows, preselected=username)

        session['username'] = user['username']
        session['role'] = user['role']
        conn.close()
        return redirect(url_for('index'))

    preselected = request.args.get('user', users_rows[0]['username'] if users_rows else '')
    conn.close()
    return render_template('login.html', users=users_rows, preselected=preselected)


@app.route('/logout')
def logout():
    session.pop('username', None)
    session.pop('role', None)
    return redirect(url_for('login'))


@app.route('/api/search')
@login_required
def api_search():
    q = request.args.get('q', '').strip()
    if len(q) < 2:
        return jsonify([])

    tokens = [normalize_pl(t) for t in q.split() if t.strip()]
    if not tokens:
        return jsonify([])

    conn = get_db()
    cur = conn.cursor()
    src_to_pl, rules = load_glossary_structures(cur)

    cur.execute("""
    SELECT DISTINCT p.kod, p.nazwa, p.jm_podstawowa, p.stan_biezacy, p.nr_katalogowy, p.kod_dostawcy, p.kod_producenta, p.kod_ean
    FROM products p
    LEFT JOIN product_eans pe ON p.kod = pe.kod_towaru
    """)

    all_rows = cur.fetchall()
    matched = []
    exact_q_norm = normalize_pl(q)

    for r in all_rows:
        kod_norm = normalize_pl(r['kod'])
        nazwa_expanded = expand_product_search_blob(r['nazwa'], src_to_pl)
        nr_kat_norm = normalize_pl(r['nr_katalogowy'])
        kod_dost_norm = normalize_pl(r['kod_dostawcy'])
        kod_prod_norm = normalize_pl(r['kod_producenta'])
        ean_norm = normalize_pl(r['kod_ean'])

        searchable_blob = f"{kod_norm} {nazwa_expanded} {nr_kat_norm} {kod_dost_norm} {kod_prod_norm} {ean_norm}"

        if all(tok in searchable_blob for tok in tokens):
            if exact_q_norm in (kod_norm, nr_kat_norm, kod_dost_norm, ean_norm):
                rank = 1
            elif kod_norm.startswith(exact_q_norm) or nr_kat_norm.startswith(exact_q_norm):
                rank = 2
            elif exact_q_norm in normalize_pl(r['nazwa']):
                rank = 3
            else:
                rank = 4
            matched.append((rank, r))

    if not matched:
        cur.execute("""
        SELECT DISTINCT p.kod, p.nazwa, p.jm_podstawowa, p.stan_biezacy, p.nr_katalogowy, p.kod_dostawcy, p.kod_producenta, p.kod_ean
        FROM products p
        JOIN product_eans pe ON p.kod = pe.kod_towaru
        WHERE pe.ean LIKE ?
        LIMIT 30
        """, (f"%{q}%",))
        for r in cur.fetchall():
            matched.append((1, r))

    if is_admin_session():
        cur.execute("SELECT kod_towaru, COALESCE(SUM(ilosc_podstawowa), 0) AS suma_spis FROM inventory_entries GROUP BY kod_towaru")
    else:
        cur.execute(
            "SELECT kod_towaru, COALESCE(SUM(ilosc_podstawowa), 0) AS suma_spis FROM inventory_entries WHERE uzytkownik = ? GROUP BY kod_towaru",
            (session['username'],)
        )
    spis_map = {row['kod_towaru']: float(row['suma_spis'] or 0) for row in cur.fetchall()}

    matched.sort(key=lambda x: (
        0 if spis_map.get(x[1]['kod'], 0.0) == 0.0 else 1,
        -(float(x[1]['stan_biezacy'] or 0.0)),
        x[0],
        x[1]['nazwa'] or ''
    ))
    top_rows = [r for _, r in matched[:40]]

    results = []
    for r in top_rows:
        kod = r['kod']
        cur.execute("SELECT jmz, przelicznik, is_default FROM product_units WHERE kod_towaru = ? ORDER BY is_default DESC, jmz ASC", (kod,))
        units = [dict(u) for u in cur.fetchall()]

        if is_admin_session():
            cur.execute(
                "SELECT id, miejsce, ilosc_wpisana, jednostka, przelicznik, ilosc_podstawowa, uzytkownik, uwagi, created_at FROM inventory_entries WHERE kod_towaru = ? ORDER BY id DESC",
                (kod,)
            )
        else:
            cur.execute(
                "SELECT id, miejsce, ilosc_wpisana, jednostka, przelicznik, ilosc_podstawowa, uzytkownik, uwagi, created_at FROM inventory_entries WHERE kod_towaru = ? AND uzytkownik = ? ORDER BY id DESC",
                (kod, session['username'])
            )
        entries = [dict(e) for e in cur.fetchall()]
        suma_spis = round(sum(e['ilosc_podstawowa'] for e in entries), 4)
        pl_hint = translate_product_name(r['nazwa'], rules)

        results.append({
            'kod': kod,
            'nazwa': r['nazwa'],
            'pl_hint': pl_hint,
            'jm_podstawowa': r['jm_podstawowa'],
            'stan_biezacy': r['stan_biezacy'],
            'nr_katalogowy': r['nr_katalogowy'] or '',
            'kod_dostawcy': r['kod_dostawcy'] or '',
            'kod_producenta': r['kod_producenta'] or '',
            'kod_ean': r['kod_ean'] or '',
            'units': units,
            'entries': entries,
            'suma_spis': suma_spis,
            'nie_spisany': (suma_spis == 0.0)
        })
    conn.close()
    return jsonify(results)


@app.route('/api/entry', methods=['POST'])
@login_required
def api_add_entry():
    data = request.json or {}
    kod = str(data.get('kod', '')).strip()
    jednostka = str(data.get('jednostka', '')).strip()
    miejsce = str(data.get('miejsce', '')).strip()
    uwagi = str(data.get('uwagi', '')).strip()
    force_confirm = bool(data.get('force_confirm', False))

    try:
        ilosc_wpisana = float(str(data.get('ilosc', 0)).replace(',', '.'))
    except ValueError:
        return jsonify({'error': 'Nieprawidłowa ilość liczbowa.'}), 400

    if not kod or ilosc_wpisana <= 0:
        return jsonify({'error': 'Wybierz artykuł z listy i podaj ilość większą od zera.'}), 400

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM products WHERE kod = ?", (kod,))
    prod = cur.fetchone()
    if not prod:
        conn.close()
        return jsonify({'error': 'Artykuł nie istnieje w bazie.'}), 404

    if not jednostka:
        jednostka = prod['jm_podstawowa']

    cur.execute("SELECT przelicznik FROM product_units WHERE kod_towaru = ? AND jmz = ?", (kod, jednostka))
    u_row = cur.fetchone()
    if u_row:
        przelicznik = float(u_row['przelicznik'])
    else:
        try:
            przelicznik = float(str(data.get('custom_przelicznik', 1.0)).replace(',', '.'))
        except ValueError:
            przelicznik = 1.0

    ilosc_podstawowa = round(ilosc_wpisana * przelicznik, 4)

    if is_admin_session():
        cur.execute(
            "SELECT id, miejsce, ilosc_wpisana, jednostka, ilosc_podstawowa, uzytkownik, uwagi, created_at FROM inventory_entries WHERE kod_towaru = ? ORDER BY id DESC",
            (kod,)
        )
    else:
        cur.execute(
            "SELECT id, miejsce, ilosc_wpisana, jednostka, ilosc_podstawowa, uzytkownik, uwagi, created_at FROM inventory_entries WHERE kod_towaru = ? AND uzytkownik = ? ORDER BY id DESC",
            (kod, session['username'])
        )
    existing = [dict(e) for e in cur.fetchall()]
    dotychczasowa_suma = sum(e['ilosc_podstawowa'] for e in existing)
    nowa_suma = round(dotychczasowa_suma + ilosc_podstawowa, 4)
    stan_biezacy = float(prod['stan_biezacy'])

    warnings = []
    if len(existing) > 0:
        warnings.append(
            f"TEN ARTYKUŁ ZOSTAŁ JUŻ WCZEŚNIEJ SPISANY ({len(existing)} wpis/y)! Dotychczasowa ilość: {dotychczasowa_suma:g} {prod['jm_podstawowa']}."
        )

    if nowa_suma > stan_biezacy:
        roznica = round(nowa_suma - stan_biezacy, 4)
        warnings.append(
            f"PRZEKROCZENIE STANU MAGAZYNOWEGO! Stan w systemie: {stan_biezacy:g} {prod['jm_podstawowa']}, a łączna suma wyniesie: {nowa_suma:g} {prod['jm_podstawowa']} (nadwyżka: +{roznica:g} {prod['jm_podstawowa']})."
        )

    if warnings and not force_confirm:
        conn.close()
        return jsonify({
            'status': 'warning',
            'warnings': warnings,
            'existing_entries': existing,
            'stan_biezacy': stan_biezacy,
            'dotychczasowa_suma': dotychczasowa_suma,
            'dodawana_ilosc': ilosc_podstawowa,
            'nowa_suma': nowa_suma,
            'jm_podstawowa': prod['jm_podstawowa']
        })

    now_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    cur.execute("""
    INSERT INTO inventory_entries (
        kod_towaru, miejsce, ilosc_wpisana, jednostka, przelicznik,
        ilosc_podstawowa, ilosc_pierwotna, uzytkownik, uwagi, created_at, edited
    )
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
    """, (
        kod, miejsce, ilosc_wpisana, jednostka, przelicznik,
        ilosc_podstawowa, ilosc_podstawowa, session['username'], uwagi, now_str
    ))
    new_id = cur.lastrowid

    conn.commit()
    conn.close()
    return jsonify({
        'status': 'ok',
        'id': new_id,
        'message': f'Dodano {ilosc_wpisana:g} {jednostka} (= {ilosc_podstawowa:g} {prod["jm_podstawowa"]}) dla {kod}.'
    })


@app.route('/api/updates')
@login_required
def api_updates():
    """Lekki endpoint do dyskretnego paska powiadomień o nowych wpisach dodanych w bazie."""
    since_id = int(request.args.get('since_id', 0))
    conn = get_db()
    cur = conn.cursor()

    if is_admin_session():
        cur.execute("SELECT COALESCE(MAX(id), 0) AS max_id, COUNT(*) AS new_cnt FROM inventory_entries WHERE id > ?", (since_id,))
    else:
        cur.execute(
            "SELECT COALESCE(MAX(id), 0) AS max_id, COUNT(*) AS new_cnt FROM inventory_entries WHERE id > ? AND uzytkownik = ?",
            (since_id, session['username'])
        )
    row = cur.fetchone()
    conn.close()
    return jsonify({
        'max_id': int(row['max_id'] or since_id),
        'new_count': int(row['new_cnt'] or 0)
    })


@app.route('/api/entries')
@login_required
def api_entries():
    author_filter = request.args.get('author', 'Wszyscy').strip()
    search_filter = request.args.get('q', '').strip()

    conn = get_db()
    cur = conn.cursor()

    where_clauses = ["1=1"]
    params = []

    if not is_admin_session():
        where_clauses.append("e.uzytkownik = ?")
        params.append(session['username'])
    elif author_filter and author_filter != 'Wszyscy':
        where_clauses.append("e.uzytkownik = ?")
        params.append(author_filter)

    if search_filter:
        like = f"%{search_filter}%"
        where_clauses.append("(e.kod_towaru LIKE ? OR p.nazwa LIKE ? OR e.miejsce LIKE ? OR e.uwagi LIKE ?)")
        params.extend([like, like, like, like])

    where_sql = " AND ".join(where_clauses)

    cur.execute(f"""
    SELECT e.id, e.kod_towaru, p.nazwa, p.jm_podstawowa, p.stan_biezacy,
           COALESCE(e.miejsce, '') AS miejsce,
           e.ilosc_wpisana, e.jednostka, e.przelicznik, e.ilosc_podstawowa,
           COALESCE(e.ilosc_pierwotna, e.ilosc_podstawowa) AS ilosc_pierwotna,
           e.uzytkownik, e.uwagi, e.created_at,
           COALESCE(e.edited, 0) AS edited, e.edited_at, e.edited_by
    FROM inventory_entries e
    JOIN products p ON e.kod_towaru = p.kod
    WHERE {where_sql}
    ORDER BY e.id DESC
    LIMIT 500
    """, params)
    entries = [dict(r) for r in cur.fetchall()]

    for e in entries:
        cur.execute(
            "SELECT jmz, przelicznik, is_default FROM product_units WHERE kod_towaru = ? ORDER BY is_default DESC, jmz ASC",
            (e['kod_towaru'],)
        )
        e['units'] = [dict(u) for u in cur.fetchall()]

    cur.execute(f"""
    SELECT e.kod_towaru, p.nazwa, p.jm_podstawowa, p.stan_biezacy,
           SUM(e.ilosc_podstawowa) AS suma_spis,
           COUNT(e.id) AS liczba_wpisow,
           MAX(COALESCE(e.edited, 0)) AS ma_edytowane,
           MAX(e.id) AS last_id
    FROM inventory_entries e
    JOIN products p ON e.kod_towaru = p.kod
    WHERE {where_sql}
    GROUP BY e.kod_towaru
    ORDER BY last_id DESC
    """, params)
    aggregated = [dict(r) for r in cur.fetchall()]

    if is_admin_session():
        cur.execute("SELECT COALESCE(MAX(id), 0) AS max_id FROM inventory_entries")
    else:
        cur.execute("SELECT COALESCE(MAX(id), 0) AS max_id FROM inventory_entries WHERE uzytkownik = ?", (session['username'],))
    max_id = int(cur.fetchone()['max_id'] or 0)

    conn.close()
    return jsonify({
        'entries': entries,
        'aggregated': aggregated,
        'max_id': max_id,
        'scope': 'Cała baza zespołu' if is_admin_session() else f"Tylko wpisy: {session['username']}"
    })


@app.route('/api/entry/<int:entry_id>', methods=['PUT'])
@login_required
def api_update_entry(entry_id):
    data = request.json or {}
    jednostka = str(data.get('jednostka', '')).strip()
    miejsce = str(data.get('miejsce', '')).strip()
    uwagi = str(data.get('uwagi', '')).strip()

    try:
        nowa_ilosc = float(str(data.get('ilosc', 0)).replace(',', '.'))
    except (ValueError, TypeError):
        return jsonify({'error': 'Nieprawidłowa ilość liczbowa.'}), 400

    if nowa_ilosc <= 0:
        return jsonify({'error': 'Ilość musi być większa od zera.'}), 400

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM inventory_entries WHERE id = ?", (entry_id,))
    entry = cur.fetchone()
    if not entry:
        conn.close()
        return jsonify({'error': 'Nie znaleziono wpisu.'}), 404

    if not is_admin_session() and entry['uzytkownik'] != session['username']:
        conn.close()
        return jsonify({'error': 'Brak uprawnień do edycji cudzego wpisu.'}), 403

    kod = entry['kod_towaru']
    cur.execute("SELECT * FROM products WHERE kod = ?", (kod,))
    prod = cur.fetchone()
    if not prod:
        conn.close()
        return jsonify({'error': f'Artykuł o kodzie {kod} nie istnieje w bazie.'}), 404

    if not jednostka:
        jednostka = prod['jm_podstawowa']

    cur.execute("SELECT przelicznik FROM product_units WHERE kod_towaru = ? AND jmz = ?", (kod, jednostka))
    u_row = cur.fetchone()
    if u_row:
        przelicznik = float(u_row['przelicznik'])
    elif jednostka == entry['jednostka']:
        przelicznik = float(entry['przelicznik'])
    else:
        przelicznik = 1.0

    nowa_podstawowa = round(nowa_ilosc * przelicznik, 4)
    pierwotna = entry['ilosc_pierwotna'] if entry['ilosc_pierwotna'] is not None else entry['ilosc_podstawowa']
    now_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    cur.execute("""
    UPDATE inventory_entries
    SET miejsce = ?,
        ilosc_wpisana = ?,
        jednostka = ?,
        przelicznik = ?,
        ilosc_podstawowa = ?,
        ilosc_pierwotna = ?,
        uwagi = ?,
        edited = 1,
        edited_at = ?,
        edited_by = ?
    WHERE id = ?
    """, (
        miejsce, nowa_ilosc, jednostka, przelicznik, nowa_podstawowa,
        pierwotna, uwagi, now_str, session['username'], entry_id
    ))

    conn.commit()
    conn.close()
    return jsonify({'status': 'ok', 'message': 'Zaktualizowano wpis i oznaczono jako edytowany.'})


@app.route('/api/entry/<int:entry_id>', methods=['DELETE'])
@login_required
def api_delete_entry(entry_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT uzytkownik FROM inventory_entries WHERE id = ?", (entry_id,))
    entry = cur.fetchone()
    if not entry:
        conn.close()
        return jsonify({'error': 'Nie znaleziono wpisu.'}), 404

    if not is_admin_session() and entry['uzytkownik'] != session['username']:
        conn.close()
        return jsonify({'error': 'Brak uprawnień do usunięcia cudzego wpisu.'}), 403

    cur.execute("DELETE FROM inventory_entries WHERE id = ?", (entry_id,))
    conn.commit()
    conn.close()
    return jsonify({'status': 'ok'})


def generate_full_optima_txt(only_counted=False):
    conn = get_db()
    cur = conn.cursor()
    if only_counted:
        cur.execute("""
        SELECT kod_towaru AS kod, COALESCE(SUM(ilosc_podstawowa), 0) AS suma
        FROM inventory_entries
        GROUP BY kod_towaru
        ORDER BY kod_towaru ASC
        """)
    else:
        cur.execute("""
        SELECT p.kod AS kod, COALESCE(SUM(e.ilosc_podstawowa), 0) AS suma
        FROM products p
        LEFT JOIN inventory_entries e ON p.kod = e.kod_towaru
        GROUP BY p.kod
        ORDER BY p.kod ASC
        """)
    rows = cur.fetchall()
    conn.close()

    lines = []
    for r in rows:
        val = round(float(r['suma'] or 0), 4)
        val_str = "0" if val == 0 else f"{val:g}"
        lines.append(f"{r['kod']};{val_str}")
    return "\r\n".join(lines)


@app.route('/admin/export/txt')
@admin_required
def admin_export_txt():
    mode = request.args.get('mode', 'all')
    only_counted = (mode == 'counted')
    content = generate_full_optima_txt(only_counted=only_counted)
    suffix = 'tylko_spisane' if only_counted else 'pelna_baza_optima'
    filename = f"inwentaryzacja_optima_{suffix}_{datetime.now().strftime('%Y%m%d_%H%M')}.txt"
    return Response(
        content.encode('utf-8'),
        mimetype='text/plain; charset=utf-8',
        headers={'Content-Disposition': f'attachment; filename={filename}'}
    )


@app.route('/admin/export/csv')
@admin_required
def admin_export_csv():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
    SELECT e.id, e.kod_towaru, p.nazwa, p.jm_podstawowa, p.stan_biezacy,
           COALESCE(e.miejsce, '') AS miejsce,
           e.ilosc_wpisana, e.jednostka, e.przelicznik, e.ilosc_podstawowa,
           e.uzytkownik, e.created_at, COALESCE(e.edited, 0) AS edited,
           COALESCE(e.edited_at, '') AS edited_at, COALESCE(e.uwagi, '') AS uwagi
    FROM inventory_entries e
    JOIN products p ON e.kod_towaru = p.kod
    ORDER BY e.id DESC
    """)
    rows = cur.fetchall()
    conn.close()

    output = io.StringIO()
    writer = csv.writer(output, delimiter=';')
    writer.writerow([
        'ID', 'Kod Comarch', 'Nazwa towaru', 'Lokalizacja',
        'Ilość wpisana', 'Jednostka', 'Przelicznik', 'Ilość podstawowa',
        'JM podstawowa', 'Stan bieżący Optima', 'Operator',
        'Data dodania', 'Edytowano', 'Data edycji', 'Uwagi'
    ])
    for r in rows:
        writer.writerow([
            r['id'], r['kod_towaru'], r['nazwa'], r['miejsce'],
            str(r['ilosc_wpisana']).replace('.', ','), r['jednostka'],
            str(r['przelicznik']).replace('.', ','),
            str(r['ilosc_podstawowa']).replace('.', ','),
            r['jm_podstawowa'], str(r['stan_biezacy']).replace('.', ','),
            r['uzytkownik'], r['created_at'],
            'TAK' if r['edited'] else 'NIE', r['edited_at'], r['uwagi']
        ])

    filename = f"inwentaryzacja_szczegolowa_{datetime.now().strftime('%Y%m%d_%H%M')}.csv"
    return Response(
        output.getvalue().encode('utf-8-sig'),
        mimetype='text/csv; charset=utf-8',
        headers={'Content-Disposition': f'attachment; filename={filename}'}
    )


@app.route('/admin', methods=['GET', 'POST'])
@admin_required
def admin():
    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'add_user':
            new_user = request.form.get('new_username', '').strip()
            new_role = request.form.get('new_role', 'employee').strip()
            new_pass = request.form.get('new_password', '').strip()

            if new_role not in ('employee', 'admin'):
                new_role = 'employee'

            if not new_user:
                flash('Podaj nazwę nowego użytkownika.', 'error')
            elif new_role == 'admin' and not new_pass:
                flash('Konto administratora musi posiadać hasło.', 'error')
            else:
                conn = get_db()
                cur = conn.cursor()
                try:
                    pwd_hash = hash_password(new_pass) if (new_role == 'admin' and new_pass) else None
                    cur.execute(
                        "INSERT INTO users (username, role, password_hash, active) VALUES (?, ?, ?, 1)",
                        (new_user, new_role, pwd_hash)
                    )
                    conn.commit()
                    if new_role == 'admin':
                        flash(f'Dodano administratora: {new_user} (z hasłem).', 'success')
                    else:
                        flash(f'Dodano użytkownika: {new_user} (bez hasła).', 'success')
                except Exception:
                    flash(f'Użytkownik „{new_user}” już istnieje.', 'error')
                finally:
                    conn.close()
        elif action == 'delete_user':
            uid = request.form.get('user_id')
            if uid:
                conn = get_db()
                cur = conn.cursor()
                cur.execute("SELECT id, username, role FROM users WHERE id = ?", (uid,))
                u = cur.fetchone()
                if not u:
                    flash('Nie znaleziono wskazanego użytkownika.', 'error')
                elif u['username'] == session['username']:
                    flash('Nie możesz usunąć aktualnie zalogowanego użytkownika.', 'error')
                elif u['role'] == 'admin':
                    cur.execute("SELECT COUNT(*) FROM users WHERE role = 'admin'")
                    admin_cnt = cur.fetchone()[0]
                    if admin_cnt <= 1:
                        flash('Nie można usunąć ostatniego konta administratora.', 'error')
                    else:
                        cur.execute("DELETE FROM users WHERE id = ?", (uid,))
                        conn.commit()
                        flash(f'Usunięto administratora: {u["username"]}.', 'success')
                else:
                    cur.execute("DELETE FROM users WHERE id = ?", (uid,))
                    conn.commit()
                    flash(f'Usunięto użytkownika: {u["username"]}.', 'success')
                conn.close()
        elif action == 'change_password':
            uid = request.form.get('user_id')
            new_pass = request.form.get('updated_password', '').strip()
            if uid:
                conn = get_db()
                cur = conn.cursor()
                cur.execute("SELECT id, username, role FROM users WHERE id = ?", (uid,))
                u = cur.fetchone()
                if not u:
                    flash('Nie znaleziono użytkownika.', 'error')
                elif u['role'] == 'admin' and not new_pass:
                    flash('Konto administratora nie może być pozbawione hasła.', 'error')
                else:
                    pwd_hash = hash_password(new_pass) if (u['role'] == 'admin' or new_pass) else None
                    cur.execute("UPDATE users SET password_hash = ? WHERE id = ?", (pwd_hash, uid))
                    conn.commit()
                    flash(f'Zaktualizowano ustawienia hasła dla: {u["username"]}.', 'success')
                conn.close()
        elif action == 'upload_stany':
            file = request.files.get('file_stany')
            if file and file.filename:
                fname = secure_filename(file.filename)
                fpath = os.path.join(app.config['UPLOAD_FOLDER'], fname)
                file.save(fpath)
                try:
                    cnt = import_stany_xlsx(fpath, session['username'])
                    flash(f'Zaimportowano stany magazynowe: {cnt} pozycji.', 'success')
                except Exception as e:
                    flash(f'Błąd importu stanów: {str(e)}', 'error')
        elif action == 'upload_cennik':
            file = request.files.get('file_cennik')
            if file and file.filename:
                fname = secure_filename(file.filename)
                fpath = os.path.join(app.config['UPLOAD_FOLDER'], fname)
                file.save(fpath)
                try:
                    cnt_c, cnt_u = import_cennik_xls(fpath, session['username'])
                    flash(f'Zaimportowano cennik ({cnt_c} pozycji) oraz jednostki pomocnicze ({cnt_u} przeliczników).', 'success')
                except Exception as e:
                    flash(f'Błąd importu cennika/jednostek: {str(e)}', 'error')
        elif action == 'add_glossary':
            src_term = request.form.get('source_term', '').strip().lower()
            tgt_term = request.form.get('target_term', '').strip().lower()
            category = request.form.get('category', 'DE->PL').strip()
            if src_term and tgt_term:
                conn = get_db()
                cur = conn.cursor()
                cur.execute(
                    "INSERT OR REPLACE INTO glossary_terms (source_term, target_term, category) VALUES (?, ?, ?)",
                    (src_term, tgt_term, category)
                )
                conn.commit()
                conn.close()
                flash(f'Dodano wpis do słownika: "{src_term}" → "{tgt_term}" ({category}).', 'success')
            else:
                flash('Podaj oba pola: słowo/skrót z bazy oraz polskie znaczenie.', 'error')
        elif action == 'delete_glossary':
            term_id = request.form.get('term_id')
            if term_id:
                conn = get_db()
                cur = conn.cursor()
                cur.execute("DELETE FROM glossary_terms WHERE id = ?", (term_id,))
                conn.commit()
                conn.close()
                flash('Usunięto pozycję ze słownika.', 'success')
        elif action == 'clear_entries':
            conn = get_db()
            cur = conn.cursor()
            cur.execute("DELETE FROM inventory_entries")
            conn.commit()
            conn.close()
            flash('Wyczyszczono wszystkie wpisy ze spisu inwentaryzacyjnego.', 'success')

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM products")
    prod_count = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM product_units WHERE is_default = 0")
    alt_units_count = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM inventory_entries")
    entries_count = cur.fetchone()[0]
    cur.execute("SELECT COUNT(DISTINCT kod_towaru) FROM inventory_entries")
    counted_products_count = cur.fetchone()[0]
    cur.execute("""
    SELECT uzytkownik, COUNT(*) AS liczba_wpisow, MAX(created_at) AS ostatni_wpis
    FROM inventory_entries
    GROUP BY uzytkownik
    ORDER BY liczba_wpisow DESC
    """)
    users_stats = [dict(u) for u in cur.fetchall()]
    cur.execute("SELECT id, username, role, (password_hash IS NOT NULL) AS has_password FROM users ORDER BY id ASC")
    managed_users = [dict(u) for u in cur.fetchall()]
    cur.execute("SELECT * FROM import_logs ORDER BY created_at DESC LIMIT 15")
    logs = [dict(l) for l in cur.fetchall()]
    cur.execute("SELECT id, source_term, target_term, category FROM glossary_terms ORDER BY category ASC, source_term ASC")
    glossary = [dict(g) for g in cur.fetchall()]
    conn.close()

    return render_template(
        'admin.html',
        username=session['username'],
        prod_count=prod_count,
        alt_units_count=alt_units_count,
        entries_count=entries_count,
        counted_products_count=counted_products_count,
        users_stats=users_stats,
        managed_users=managed_users,
        logs=logs,
        glossary=glossary
    )


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5001, debug=True)
