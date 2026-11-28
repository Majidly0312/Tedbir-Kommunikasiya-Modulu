import os
import re
import json
import sqlite3
import secrets
from contextlib import contextmanager
from datetime import datetime, timedelta
from functools import wraps
from pathlib import Path

from flask import Flask, render_template, request, redirect, url_for, session, jsonify, flash, g
from werkzeug.security import generate_password_hash, check_password_hash

BASE = Path(__file__).resolve().parent
DATA_DIR = BASE / 'data'
DB_PATH = DATA_DIR / 'communication.db'
SESSION_TIMEOUT_SECONDS = 45
MAX_MESSAGE_LENGTH = 2000


def load_secret_key():
    configured = os.environ.get('SECRET_KEY')
    if configured:
        return configured
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    key_file = DATA_DIR / '.secret_key'
    if key_file.exists():
        return key_file.read_text(encoding='utf-8').strip()
    key = secrets.token_urlsafe(48)
    key_file.write_text(key, encoding='utf-8')
    try:
        key_file.chmod(0o600)
    except OSError:
        pass
    return key


app = Flask(__name__)
app.config.update(
    SECRET_KEY=load_secret_key(),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE='Lax',
    PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
    MAX_CONTENT_LENGTH=1024 * 1024,
)

ROLE_LABELS = {'admin': 'İdarəçi', 'presenter': 'Aparıcı', 'supervisor': 'Nəzarətçi'}
PRIORITIES = {'normal', 'important', 'urgent'}
ORDER_STATUSES = {'accepted', 'preparing', 'delivered', 'rejected'}
BREAK_STATUSES = {'approved', 'rejected'}

CATEGORIES = {
    'Sifarişlər': ['Su lazımdır', 'Çay lazımdır', 'Qəhvə lazımdır', 'Su bitib', 'İsti çay/qəhvə lazımdır', 'Kömək lazımdır'],
    'Tədbir axını': ['Komandalar hazırdır?', 'Növbəti mərhələyə hazırıq', '5 dəqiqə gözləyin', '10 dəqiqə gözləyin', 'Başlamağa hazırıq', 'Tədbiri dayandırın', 'Fasilə təklifi'],
    'Texniki': ['Mikrofonu bağla', 'Mikrofonu aç', 'Səs problemi', 'Ekran problemi', 'Proyektor problemi', 'Şəbəkə problemi', 'Texniki kömək lazımdır'],
    'Komandalar və iştirakçılar': ['Komanda hazırdır', 'Komanda yerində deyil', 'İştirakçı gecikir', 'İştirakçılar əyləşib', 'Komanda problemi var', 'Kömək tələb olunur'],
    'Zal və səhnə': ['Zal hazırdır', 'Səhnə hazırdır', 'Masa problemi', 'Oturacaq çatışmır', 'Ekran görünmür', 'Tədbirə maneə var'],
    'Təşkilati': ['Material çatışmır', 'Qələm/kağız lazımdır', 'Hakimlər gəlib', 'Qonaqlar gəlib', 'Təşkilati kömək lazımdır'],
    'Ümumi': ['Hər şey qaydasındadır', 'Təcili əlaqə saxla', 'Nəticələri yoxla', 'Vaxt xatırlatması', 'Tapşırıq tamamlandı'],
}


def now():
    return datetime.now().astimezone().isoformat(timespec='seconds')


@contextmanager
def db():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH, timeout=15)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA foreign_keys=ON')
    con.execute('PRAGMA busy_timeout=15000')
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def init_db():
    with db() as c:
        c.execute('PRAGMA journal_mode=WAL')
        c.executescript('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            display_name TEXT NOT NULL,
            role TEXT NOT NULL,
            pin_hash TEXT NOT NULL,
            active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sender_id INTEGER,
            sender_name TEXT NOT NULL,
            sender_role TEXT NOT NULL,
            body TEXT NOT NULL,
            category TEXT DEFAULT 'Mesaj',
            priority TEXT DEFAULT 'normal',
            status TEXT DEFAULT 'sent',
            created_at TEXT NOT NULL,
            read_by TEXT DEFAULT '[]',
            FOREIGN KEY(sender_id) REFERENCES users(id) ON DELETE SET NULL
        );
        CREATE TABLE IF NOT EXISTS quick_buttons (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            label TEXT NOT NULL,
            category TEXT NOT NULL,
            created_by INTEGER,
            created_at TEXT NOT NULL,
            FOREIGN KEY(created_by) REFERENCES users(id) ON DELETE SET NULL
        );
        CREATE TABLE IF NOT EXISTS breaks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            requested_by INTEGER,
            requester_name TEXT NOT NULL,
            minutes INTEGER NOT NULL,
            note TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'pending',
            admin_note TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY(requested_by) REFERENCES users(id) ON DELETE SET NULL
        );
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            message_id INTEGER,
            item TEXT NOT NULL,
            requester_name TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            updated_at TEXT NOT NULL,
            FOREIGN KEY(message_id) REFERENCES messages(id) ON DELETE SET NULL
        );
        CREATE TABLE IF NOT EXISTS active_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            token TEXT UNIQUE NOT NULL,
            user_id INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            last_seen TEXT NOT NULL,
            revoked INTEGER NOT NULL DEFAULT 0,
            user_agent TEXT DEFAULT '',
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_messages_id ON messages(id DESC);
        CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);
        CREATE INDEX IF NOT EXISTS idx_breaks_status ON breaks(status);
        CREATE INDEX IF NOT EXISTS idx_sessions_user_active ON active_sessions(user_id, revoked, last_seen);
        ''')
        if not c.execute('SELECT id FROM users LIMIT 1').fetchone():
            seeds = [
                ('admin', 'İdarəçi', 'admin', '1234'),
                ('aparici', 'Aparıcı', 'presenter', '1111'),
            ]
            for username, display_name, role, pin in seeds:
                c.execute(
                    'INSERT INTO users(username,display_name,role,pin_hash,created_at) VALUES(?,?,?,?,?)',
                    (username, display_name, role, generate_password_hash(pin), now()),
                )


def json_error(message, code=400):
    return jsonify(ok=False, error=message), code


def payload():
    return request.get_json(silent=True) or {}


def current_user():
    uid = session.get('user_id')
    token = session.get('session_token')
    if not uid or not token:
        return None
    with db() as c:
        row = c.execute('''SELECT u.* FROM users u JOIN active_sessions s ON s.user_id=u.id
                           WHERE u.id=? AND u.active=1 AND s.token=? AND s.revoked=0''', (uid, token)).fetchone()
    return row


def login_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        user = current_user()
        if not user:
            session.clear()
            if request.path.startswith('/api/'):
                return json_error('Sessiya bitib. Yenidən daxil olun.', 401)
            return redirect(url_for('login'))
        g.user = user
        return fn(*args, **kwargs)
    return wrapped


def admin_required(fn):
    @wraps(fn)
    @login_required
    def wrapped(*args, **kwargs):
        if g.user['role'] != 'admin':
            return json_error('Bu əməliyyat üçün administrator icazəsi tələb olunur.', 403)
        return fn(*args, **kwargs)
    return wrapped


def emit_placeholder(_event, _data=None):
    # v1.0 deliberately uses local polling; no external real-time service is required.
    return None


def create_message(user, body, category='Mesaj', priority='normal'):
    with db() as c:
        cur = c.execute(
            '''INSERT INTO messages(sender_id,sender_name,sender_role,body,category,priority,created_at)
               VALUES(?,?,?,?,?,?,?)''',
            (user['id'], user['display_name'], ROLE_LABELS.get(user['role'], 'İstifadəçi'), body, category, priority, now()),
        )
        row = c.execute('SELECT * FROM messages WHERE id=?', (cur.lastrowid,)).fetchone()
        return dict(row)


@app.after_request
def security_headers(response):
    response.headers.setdefault('X-Content-Type-Options', 'nosniff')
    response.headers.setdefault('X-Frame-Options', 'SAMEORIGIN')
    response.headers.setdefault('Referrer-Policy', 'same-origin')
    response.headers.setdefault('Cache-Control', 'no-store')
    return response


@app.route('/')
def index():
    return redirect(url_for('home' if current_user() else 'login'))


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip().lower()
        pin = request.form.get('pin', '').strip()
        with db() as c:
            user = c.execute('SELECT * FROM users WHERE username=? AND active=1', (username,)).fetchone()
        if user and check_password_hash(user['pin_hash'], pin):
            session.clear()
            token = secrets.token_urlsafe(32)
            timestamp = now()
            with db() as c:
                c.execute('INSERT INTO active_sessions(token,user_id,created_at,last_seen,user_agent) VALUES(?,?,?,?,?)',
                          (token, user['id'], timestamp, timestamp, request.user_agent.string[:250]))
            session.permanent = True
            session['user_id'] = user['id']
            session['session_token'] = token
            return redirect(url_for('home'))
        flash('İstifadəçi adı və ya PIN yanlışdır.')
    return render_template('login.html')


@app.route('/logout', methods=['POST'])
@login_required
def logout():
    token = session.get('session_token')
    with db() as c:
        c.execute('UPDATE active_sessions SET revoked=1 WHERE token=?', (token,))
    session.clear()
    return redirect(url_for('login'))


@app.route('/app')
@login_required
def home():
    user = g.user
    with db() as c:
        buttons = c.execute('SELECT * FROM quick_buttons ORDER BY category,label').fetchall()
        breaks = c.execute('SELECT * FROM breaks ORDER BY id DESC LIMIT 30').fetchall()
        orders = c.execute('SELECT * FROM orders ORDER BY id DESC LIMIT 30').fetchall()
        messages = c.execute('SELECT * FROM messages ORDER BY id DESC LIMIT 100').fetchall()
    return render_template('app.html', user=user, role_labels=ROLE_LABELS, categories=CATEGORIES,
                           buttons=buttons, breaks=breaks, orders=orders, messages=list(reversed(messages)))


@app.route('/admin')
@admin_required
def admin():
    return render_template('admin.html', user=g.user, role_labels=ROLE_LABELS)


@app.route('/api/heartbeat', methods=['POST'])
@login_required
def heartbeat():
    with db() as c:
        c.execute('UPDATE active_sessions SET last_seen=? WHERE token=? AND revoked=0',
                  (now(), session.get('session_token')))
    return jsonify(ok=True)


@app.route('/api/message', methods=['POST'])
@login_required
def send_message():
    data = payload()
    body = str(data.get('body') or '').strip()
    if not body:
        return json_error('Boş mesaj göndərilə bilməz.')
    if len(body) > MAX_MESSAGE_LENGTH:
        return json_error(f'Mesaj {MAX_MESSAGE_LENGTH} simvoldan uzun ola bilməz.')
    category = str(data.get('category') or 'Mesaj').strip()[:60]
    priority = data.get('priority', 'normal')
    if priority not in PRIORITIES:
        priority = 'normal'
    message = create_message(g.user, body, category, priority)
    if category == 'Sifarişlər':
        with db() as c:
            c.execute('INSERT INTO orders(message_id,item,requester_name,updated_at) VALUES(?,?,?,?)',
                      (message['id'], body, g.user['display_name'], now()))
    return jsonify(ok=True, message=message)


@app.route('/api/state')
@login_required
def api_state():
    with db() as c:
        messages = [dict(x) for x in c.execute('SELECT * FROM messages ORDER BY id DESC LIMIT 150').fetchall()][::-1]
        breaks = [dict(x) for x in c.execute('SELECT * FROM breaks ORDER BY id DESC LIMIT 30').fetchall()]
        orders = [dict(x) for x in c.execute('SELECT * FROM orders ORDER BY id DESC LIMIT 30').fetchall()]
        buttons = [dict(x) for x in c.execute('SELECT * FROM quick_buttons ORDER BY category,label').fetchall()]
    return jsonify(messages=messages, breaks=breaks, orders=orders, buttons=buttons)


@app.route('/api/read', methods=['POST'])
@login_required
def mark_read():
    ids = payload().get('ids', [])
    if not isinstance(ids, list):
        return json_error('Mesaj siyahısı yanlışdır.')
    with db() as c:
        for mid in ids[:150]:
            try:
                mid = int(mid)
            except (TypeError, ValueError):
                continue
            row = c.execute('SELECT read_by FROM messages WHERE id=?', (mid,)).fetchone()
            if row:
                readers = json.loads(row['read_by'] or '[]')
                if g.user['display_name'] not in readers:
                    readers.append(g.user['display_name'])
                c.execute('UPDATE messages SET read_by=? WHERE id=?', (json.dumps(readers, ensure_ascii=False), mid))
    return jsonify(ok=True)


@app.route('/api/button', methods=['POST'])
@login_required
def add_button():
    data = payload()
    label = str(data.get('label') or '').strip()
    category = str(data.get('category') or 'Fərdi').strip()
    if not label or len(label) > 90 or len(category) > 40:
        return json_error('Düymə mətni 1–90, kateqoriya isə maksimum 40 simvol olmalıdır.')
    with db() as c:
        cur = c.execute('INSERT INTO quick_buttons(label,category,created_by,created_at) VALUES(?,?,?,?)',
                        (label, category, g.user['id'], now()))
        button = dict(c.execute('SELECT * FROM quick_buttons WHERE id=?', (cur.lastrowid,)).fetchone())
    return jsonify(ok=True, button=button)


@app.route('/api/button/<int:bid>', methods=['DELETE'])
@admin_required
def delete_button(bid):
    with db() as c:
        c.execute('DELETE FROM quick_buttons WHERE id=?', (bid,))
    return jsonify(ok=True)


@app.route('/api/break', methods=['POST'])
@login_required
def request_break():
    data = payload()
    try:
        minutes = max(1, min(180, int(data.get('minutes', 10))))
    except (TypeError, ValueError):
        return json_error('Fasilə müddəti düzgün deyil.')
    note = str(data.get('note') or '').strip()[:300]
    with db() as c:
        cur = c.execute('''INSERT INTO breaks(requested_by,requester_name,minutes,note,status,created_at,updated_at)
                           VALUES(?,?,?,?,?,?,?)''',
                        (g.user['id'], g.user['display_name'], minutes, note, 'pending', now(), now()))
        br = dict(c.execute('SELECT * FROM breaks WHERE id=?', (cur.lastrowid,)).fetchone())
    create_message(g.user, f'{minutes} dəqiqəlik fasilə təsdiq üçün göndərildi. {note}'.strip(), 'Fasilə', 'important')
    return jsonify(ok=True, break_request=br)


@app.route('/api/break/<int:bid>', methods=['POST'])
@admin_required
def update_break(bid):
    data = payload()
    status = data.get('status')
    if status not in BREAK_STATUSES:
        return json_error('Fasilə statusu yanlışdır.')
    note = str(data.get('note') or '').strip()[:300]
    with db() as c:
        cur = c.execute('UPDATE breaks SET status=?,admin_note=?,updated_at=? WHERE id=? AND status=?',
                        (status, note, now(), bid, 'pending'))
        if not cur.rowcount:
            return json_error('Sorğu tapılmadı və ya artıq cavablandırılıb.', 404)
    create_message(g.user, f"Fasilə sorğusu #{bid}: {'TƏSDİQLƏNDİ' if status == 'approved' else 'RƏDD EDİLDİ'}. {note}".strip(), 'Fasilə', 'important')
    return jsonify(ok=True)


@app.route('/api/order/<int:oid>', methods=['POST'])
@login_required
def update_order(oid):
    if g.user['role'] not in ('admin', 'presenter'):
        return json_error('Sifariş statusunu yalnız administrator və aparıcı dəyişə bilər.', 403)
    status = payload().get('status')
    if status not in ORDER_STATUSES:
        return json_error('Sifariş statusu yanlışdır.')
    with db() as c:
        cur = c.execute('UPDATE orders SET status=?,updated_at=? WHERE id=?', (status, now(), oid))
        if not cur.rowcount:
            return json_error('Sifariş tapılmadı.', 404)
    return jsonify(ok=True)


@app.route('/api/change-pin', methods=['POST'])
@login_required
def change_pin():
    data = payload()
    old_pin = str(data.get('old_pin') or '')
    new_pin = str(data.get('new_pin') or '')
    if not check_password_hash(g.user['pin_hash'], old_pin):
        return json_error('Cari PIN yanlışdır.')
    if len(new_pin) < 4 or len(new_pin) > 12 or not new_pin.isdigit():
        return json_error('Yeni PIN 4–12 rəqəm olmalıdır.')
    with db() as c:
        c.execute('UPDATE users SET pin_hash=? WHERE id=?', (generate_password_hash(new_pin), g.user['id']))
        c.execute('UPDATE active_sessions SET revoked=1 WHERE user_id=? AND token!=?',
                  (g.user['id'], session.get('session_token')))
    return jsonify(ok=True)


@app.route('/api/admin/summary')
@admin_required
def admin_summary():
    cutoff = (datetime.now().astimezone() - timedelta(seconds=SESSION_TIMEOUT_SECONDS)).isoformat(timespec='seconds')
    with db() as c:
        users = c.execute('SELECT COUNT(*) n FROM users').fetchone()['n']
        active_users = c.execute('SELECT COUNT(*) n FROM users WHERE active=1').fetchone()['n']
        messages = c.execute('SELECT COUNT(*) n FROM messages').fetchone()['n']
        pending_orders = c.execute("SELECT COUNT(*) n FROM orders WHERE status='pending'").fetchone()['n']
        pending_breaks = c.execute("SELECT COUNT(*) n FROM breaks WHERE status='pending'").fetchone()['n']
        online = c.execute('''SELECT COUNT(DISTINCT user_id) n FROM active_sessions
                             WHERE revoked=0 AND last_seen>=?''', (cutoff,)).fetchone()['n']
    return jsonify(users=users, active_users=active_users, messages=messages,
                   pending_orders=pending_orders, pending_breaks=pending_breaks, online=online)


@app.route('/api/admin/data')
@admin_required
def admin_data():
    cutoff = (datetime.now().astimezone() - timedelta(seconds=SESSION_TIMEOUT_SECONDS)).isoformat(timespec='seconds')
    with db() as c:
        users = [dict(x) for x in c.execute('SELECT id,username,display_name,role,active,created_at FROM users ORDER BY display_name').fetchall()]
        sessions = [dict(x) for x in c.execute('''SELECT s.id,s.user_id,u.display_name,u.username,u.role,s.created_at,s.last_seen,s.user_agent
                          FROM active_sessions s JOIN users u ON u.id=s.user_id
                          WHERE s.revoked=0 AND s.last_seen>=? ORDER BY s.last_seen DESC''', (cutoff,)).fetchall()]
        orders = [dict(x) for x in c.execute('SELECT * FROM orders ORDER BY id DESC LIMIT 50').fetchall()]
        breaks = [dict(x) for x in c.execute('SELECT * FROM breaks ORDER BY id DESC LIMIT 50').fetchall()]
        buttons = [dict(x) for x in c.execute('SELECT * FROM quick_buttons ORDER BY category,label').fetchall()]
    return jsonify(users=users, sessions=sessions, orders=orders, breaks=breaks, buttons=buttons)


@app.route('/api/admin/users', methods=['POST'])
@admin_required
def admin_create_user():
    data = payload()
    username = str(data.get('username') or '').strip().lower()
    name = str(data.get('display_name') or '').strip()
    role = data.get('role')
    pin = str(data.get('pin') or '')
    if not re.fullmatch(r'[a-z0-9_.-]{3,32}', username):
        return json_error('İstifadəçi adı 3–32 simvol olmalı; latın hərfləri, rəqəm, nöqtə, tire və alt xətdən istifadə edilməlidir.')
    if not name or len(name) > 60 or role not in ROLE_LABELS or len(pin) < 4 or len(pin) > 12 or not pin.isdigit():
        return json_error('Ad, rol və PIN məlumatlarını yoxlayın. PIN 4–12 rəqəm olmalıdır.')
    try:
        with db() as c:
            c.execute('INSERT INTO users(username,display_name,role,pin_hash,created_at) VALUES(?,?,?,?,?)',
                      (username, name, role, generate_password_hash(pin), now()))
    except sqlite3.IntegrityError:
        return json_error('Bu istifadəçi adı artıq mövcuddur.', 409)
    return jsonify(ok=True)


@app.route('/api/admin/users/<int:uid>/active', methods=['POST'])
@admin_required
def admin_toggle_user(uid):
    data = payload()
    active = 1 if data.get('active') else 0
    if uid == g.user['id'] and not active:
        return json_error('Öz administrator hesabınızı deaktiv edə bilməzsiniz.')
    with db() as c:
        cur = c.execute('UPDATE users SET active=? WHERE id=?', (active, uid))
        if not cur.rowcount:
            return json_error('İstifadəçi tapılmadı.', 404)
        if not active:
            c.execute('UPDATE active_sessions SET revoked=1 WHERE user_id=?', (uid,))
    return jsonify(ok=True)


@app.route('/api/admin/users/<int:uid>/pin', methods=['POST'])
@admin_required
def admin_reset_pin(uid):
    pin = str(payload().get('pin') or '')
    if len(pin) < 4 or len(pin) > 12 or not pin.isdigit():
        return json_error('PIN 4–12 rəqəm olmalıdır.')
    with db() as c:
        cur = c.execute('UPDATE users SET pin_hash=? WHERE id=?', (generate_password_hash(pin), uid))
        if not cur.rowcount:
            return json_error('İstifadəçi tapılmadı.', 404)
        c.execute('UPDATE active_sessions SET revoked=1 WHERE user_id=? AND token!=?', (uid, session.get('session_token')))
    return jsonify(ok=True)


@app.route('/api/admin/sessions/<int:sid>/revoke', methods=['POST'])
@admin_required
def admin_revoke_session(sid):
    with db() as c:
        cur = c.execute('UPDATE active_sessions SET revoked=1 WHERE id=? AND revoked=0', (sid,))
        if not cur.rowcount:
            return json_error('Aktiv sessiya tapılmadı.', 404)
    return jsonify(ok=True)


@app.route('/api/admin/buttons/<int:bid>', methods=['DELETE'])
@admin_required
def admin_delete_button(bid):
    with db() as c:
        c.execute('DELETE FROM quick_buttons WHERE id=?', (bid,))
    return jsonify(ok=True)


@app.errorhandler(413)
def too_large(_error):
    return json_error('Göndərilən məlumatın həcmi çox böyükdür.', 413)


init_db()

if __name__ == '__main__':
    host = os.environ.get('HOST', '0.0.0.0')
    port = int(os.environ.get('PORT', '5000'))
    print(f'Tədbir Kommunikasiya Modulu: http://{host}:{port}')
    app.run(host=host, port=port, debug=False, threaded=True)
