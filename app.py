import sqlite3
import json
import os
from datetime import datetime, date, timedelta
from flask import Flask, request, jsonify, send_from_directory, g

app = Flask(__name__)
DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'pomodoro.db')

def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(DB, detect_types=sqlite3.PARSE_DECLTYPES)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA journal_mode=WAL")
    return g.db

@app.teardown_appcontext
def close_db(exception):
    db = g.pop('db', None)
    if db:
        db.close()

def init_db():
    db = sqlite3.connect(DB)
    db.executescript('''
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            completed INTEGER DEFAULT 0,
            pomodoros INTEGER DEFAULT 0,
            created_at TEXT DEFAULT (datetime('now','localtime')),
            sort_order INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id INTEGER,
            duration INTEGER NOT NULL,
            type TEXT NOT NULL,
            completed_at TEXT DEFAULT (datetime('now','localtime'))
        );
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
    ''')
    db.commit()
    # default settings
    defaults = {
        'focus_duration': '25',
        'short_break_duration': '5',
        'long_break_duration': '15',
        'long_break_interval': '4',
    }
    for k, v in defaults.items():
        db.execute("INSERT OR IGNORE INTO settings(key, value) VALUES(?, ?)", (k, v))
    db.commit()
    db.close()

# ---------- tasks ----------

@app.route('/api/tasks', methods=['GET'])
def get_tasks():
    db = get_db()
    rows = db.execute("SELECT * FROM tasks ORDER BY sort_order, id").fetchall()
    return jsonify([dict(r) for r in rows])

@app.route('/api/tasks', methods=['POST'])
def create_task():
    data = request.json
    title = data.get('title', '').strip()
    if not title:
        return jsonify({'error': 'title required'}), 400
    db = get_db()
    cur = db.execute("INSERT INTO tasks(title) VALUES(?)", (title,))
    db.commit()
    row = db.execute("SELECT * FROM tasks WHERE id=?", (cur.lastrowid,)).fetchone()
    return jsonify(dict(row)), 201

@app.route('/api/tasks/<int:task_id>', methods=['PUT'])
def update_task(task_id):
    data = request.json
    db = get_db()
    row = db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
    if not row:
        return jsonify({'error': 'not found'}), 404
    updates = {}
    if 'title' in data:
        updates['title'] = data['title'].strip()
    if 'completed' in data:
        updates['completed'] = data['completed']
    if 'sort_order' in data:
        updates['sort_order'] = data['sort_order']
    if updates:
        cols = ', '.join(f"{k}=?" for k in updates)
        vals = list(updates.values()) + [task_id]
        db.execute(f"UPDATE tasks SET {cols} WHERE id=?", vals)
        db.commit()
    row = db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
    return jsonify(dict(row))

@app.route('/api/tasks/<int:task_id>', methods=['DELETE'])
def delete_task(task_id):
    db = get_db()
    db.execute("DELETE FROM tasks WHERE id=?", (task_id,))
    db.commit()
    return jsonify({'ok': True})

# ---------- sessions ----------

@app.route('/api/sessions', methods=['POST'])
def create_session():
    data = request.json
    task_id = data.get('task_id')
    duration = data.get('duration', 0)
    s_type = data.get('type', 'focus')
    db = get_db()
    db.execute("INSERT INTO sessions(task_id, duration, type) VALUES(?,?,?)",
               (task_id, duration, s_type))
    if task_id and s_type == 'focus':
        db.execute("UPDATE tasks SET pomodoros = pomodoros + 1 WHERE id=?", (task_id,))
    db.commit()
    return jsonify({'ok': True}), 201

@app.route('/api/stats', methods=['GET'])
def get_stats():
    db = get_db()
    today = date.today().isoformat()
    week_start = (date.today() - timedelta(days=date.today().weekday())).isoformat()

    today_count = db.execute(
        "SELECT COUNT(*) FROM sessions WHERE type='focus' AND date(completed_at)=?", (today,)
    ).fetchone()[0]

    today_minutes = db.execute(
        "SELECT COALESCE(SUM(duration),0) FROM sessions WHERE type='focus' AND date(completed_at)=?", (today,)
    ).fetchone()[0]

    week_data = db.execute('''
        SELECT date(completed_at) as d, COUNT(*) as cnt
        FROM sessions WHERE type='focus' AND date(completed_at) >= ?
        GROUP BY d ORDER BY d
    ''', (week_start,)).fetchall()

    total_pomodoros = db.execute("SELECT COUNT(*) FROM sessions WHERE type='focus'").fetchone()[0]
    total_minutes = db.execute("SELECT COALESCE(SUM(duration),0) FROM sessions WHERE type='focus'").fetchone()[0]

    # build week array
    week = {}
    for i in range(7):
        day = (date.today() - timedelta(days=date.today().weekday()) + timedelta(days=i)).isoformat()
        week[day] = 0
    for r in week_data:
        week[r['d']] = r['cnt']

    return jsonify({
        'today_count': today_count,
        'today_minutes': today_minutes,
        'week': list(week.values()),
        'week_labels': ['一','二','三','四','五','六','日'],
        'total_pomodoros': total_pomodoros,
        'total_minutes': total_minutes,
    })

# ---------- settings ----------

@app.route('/api/settings', methods=['GET'])
def get_settings():
    db = get_db()
    rows = db.execute("SELECT * FROM settings").fetchall()
    return jsonify({r['key']: r['value'] for r in rows})

@app.route('/api/settings', methods=['PUT'])
def update_settings():
    data = request.json
    db = get_db()
    for k, v in data.items():
        db.execute("INSERT OR REPLACE INTO settings(key, value) VALUES(?,?)", (k, v))
    db.commit()
    return jsonify({'ok': True})

# ---------- frontend ----------

@app.route('/')
def index():
    return send_from_directory(os.path.dirname(os.path.abspath(__file__)), 'index.html')

if __name__ == '__main__':
    init_db()
    import socket
    hostname = socket.gethostname()
    local_ip = socket.gethostbyname(hostname)
    print("\n  [Pomodoro] Server started!\n")
    print(f"  Desktop: http://127.0.0.1:5000")
    print(f"  Phone:   http://{local_ip}:5000")
    print("\n  Make sure both devices are on the same WiFi network\n")
    app.run(host='0.0.0.0', port=5000, debug=False)
