from flask import Flask, request, jsonify, session
from flask_cors import CORS
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3
import os

app = Flask(__name__, static_folder='../frontend', static_url_path='')
app.secret_key = 'bizos-secret-key-change-in-production'
CORS(app, supports_credentials=True, origins=['null', 'http://localhost:5000', 'http://127.0.0.1:5000'])

DB_PATH = os.path.join(os.path.dirname(__file__), '../data/bizos.db')

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    conn.execute('''CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )''')
    conn.execute('''CREATE TABLE IF NOT EXISTS transactions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        type TEXT NOT NULL,
        category TEXT NOT NULL,
        amount REAL NOT NULL,
        description TEXT,
        date TEXT NOT NULL
    )''')
    conn.execute('''CREATE TABLE IF NOT EXISTS inventory (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        name TEXT NOT NULL,
        category TEXT NOT NULL,
        quantity INTEGER NOT NULL,
        price REAL NOT NULL
    )''')
    conn.execute('''CREATE TABLE IF NOT EXISTS clients (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        name TEXT NOT NULL,
        company TEXT,
        email TEXT,
        phone TEXT,
        status TEXT DEFAULT 'active'
    )''')
    conn.commit()
    conn.close()

def uid():
    return session.get('user_id')

def auth_required():
    if not uid():
        return jsonify({"error": "Unauthorized"}), 401
    return None

# ── STATIC FILES ──────────────────────────────────────
@app.route('/')
def index():
    return app.send_static_file('login.html')

@app.route('/dashboard')
def dashboard():
    return app.send_static_file('index.html')

# ── AUTH ──────────────────────────────────────────────
@app.route('/auth/register', methods=['POST'])
def register():
    data = request.get_json()
    name = data.get('name', '').strip()
    email = data.get('email', '').strip()
    password = data.get('password', '')
    if not name or not email or not password:
        return jsonify({"error": "All fields are required"}), 400
    if len(password) < 6:
        return jsonify({"error": "Password must be at least 6 characters"}), 400
    conn = get_db()
    existing = conn.execute('SELECT id FROM users WHERE email = ?', (email,)).fetchone()
    if existing:
        conn.close()
        return jsonify({"error": "Email already registered"}), 409
    hashed = generate_password_hash(password)
    conn.execute('INSERT INTO users (name, email, password) VALUES (?, ?, ?)', (name, email, hashed))
    conn.commit()
    user = conn.execute('SELECT * FROM users WHERE email = ?', (email,)).fetchone()
    conn.close()
    session['user_id'] = user['id']
    session['user_name'] = user['name']
    return jsonify({"message": "Account created!", "name": user['name']})

@app.route('/auth/login', methods=['POST'])
def login():
    data = request.get_json()
    email = data.get('email', '').strip()
    password = data.get('password', '')
    conn = get_db()
    user = conn.execute('SELECT * FROM users WHERE email = ?', (email,)).fetchone()
    conn.close()
    if not user or not check_password_hash(user['password'], password):
        return jsonify({"error": "Invalid email or password"}), 401
    session['user_id'] = user['id']
    session['user_name'] = user['name']
    return jsonify({"message": "Welcome back!", "name": user['name']})

@app.route('/auth/logout', methods=['POST'])
def logout():
    session.clear()
    return jsonify({"message": "Logged out!"})

@app.route('/auth/me', methods=['GET'])
def me():
    if not uid():
        return jsonify({"error": "Unauthorized"}), 401
    return jsonify({"id": uid(), "name": session.get('user_name')})

# ── TRANSACTIONS ──────────────────────────────────────
@app.route('/transactions', methods=['GET'])
def get_transactions():
    err = auth_required()
    if err: return err
    conn = get_db()
    rows = conn.execute('SELECT * FROM transactions WHERE user_id=? ORDER BY date DESC', (uid(),)).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])

@app.route('/transactions', methods=['POST'])
def add_transaction():
    err = auth_required()
    if err: return err
    data = request.get_json()
    conn = get_db()
    conn.execute('INSERT INTO transactions (user_id,type,category,amount,description,date) VALUES (?,?,?,?,?,?)',
        (uid(), data['type'], data['category'], data['amount'], data.get('description',''), data['date']))
    conn.commit()
    conn.close()
    return jsonify({"message": "Transaction added!"})

@app.route('/transactions/<int:id>', methods=['DELETE'])
def delete_transaction(id):
    err = auth_required()
    if err: return err
    conn = get_db()
    conn.execute('DELETE FROM transactions WHERE id=? AND user_id=?', (id, uid()))
    conn.commit()
    conn.close()
    return jsonify({"message": "Transaction deleted!"})

@app.route('/summary', methods=['GET'])
def get_summary():
    err = auth_required()
    if err: return err
    conn = get_db()
    income = conn.execute("SELECT COALESCE(SUM(amount),0) as t FROM transactions WHERE user_id=? AND type='income'", (uid(),)).fetchone()['t']
    expenses = conn.execute("SELECT COALESCE(SUM(amount),0) as t FROM transactions WHERE user_id=? AND type='expense'", (uid(),)).fetchone()['t']
    conn.close()
    return jsonify({"income": income, "expenses": expenses, "profit": income - expenses})

# ── INVENTORY ─────────────────────────────────────────
@app.route('/inventory', methods=['GET'])
def get_inventory():
    err = auth_required()
    if err: return err
    conn = get_db()
    rows = conn.execute('SELECT * FROM inventory WHERE user_id=? ORDER BY name ASC', (uid(),)).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])

@app.route('/inventory', methods=['POST'])
def add_product():
    err = auth_required()
    if err: return err
    data = request.get_json()
    conn = get_db()
    conn.execute('INSERT INTO inventory (user_id,name,category,quantity,price) VALUES (?,?,?,?,?)',
        (uid(), data['name'], data['category'], data['quantity'], data['price']))
    conn.commit()
    conn.close()
    return jsonify({"message": "Product added!"})

@app.route('/inventory/<int:id>', methods=['PUT'])
def update_quantity(id):
    err = auth_required()
    if err: return err
    data = request.get_json()
    conn = get_db()
    conn.execute('UPDATE inventory SET quantity=? WHERE id=? AND user_id=?', (data['quantity'], id, uid()))
    conn.commit()
    conn.close()
    return jsonify({"message": "Quantity updated!"})

@app.route('/inventory/<int:id>', methods=['DELETE'])
def delete_product(id):
    err = auth_required()
    if err: return err
    conn = get_db()
    conn.execute('DELETE FROM inventory WHERE id=? AND user_id=?', (id, uid()))
    conn.commit()
    conn.close()
    return jsonify({"message": "Product deleted!"})

# ── CLIENTS ───────────────────────────────────────────
@app.route('/clients', methods=['GET'])
def get_clients():
    err = auth_required()
    if err: return err
    conn = get_db()
    rows = conn.execute('SELECT * FROM clients WHERE user_id=? ORDER BY name ASC', (uid(),)).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])

@app.route('/clients', methods=['POST'])
def add_client():
    err = auth_required()
    if err: return err
    data = request.get_json()
    conn = get_db()
    conn.execute('INSERT INTO clients (user_id,name,company,email,phone,status) VALUES (?,?,?,?,?,?)',
        (uid(), data['name'], data.get('company',''), data.get('email',''), data.get('phone',''), 'active'))
    conn.commit()
    conn.close()
    return jsonify({"message": "Client added!"})

@app.route('/clients/<int:id>', methods=['DELETE'])
def delete_client(id):
    err = auth_required()
    if err: return err
    conn = get_db()
    conn.execute('DELETE FROM clients WHERE id=? AND user_id=?', (id, uid()))
    conn.commit()
    conn.close()
    return jsonify({"message": "Client deleted!"})

# ── ANALYTICS ─────────────────────────────────────────
@app.route('/analytics', methods=['GET'])
def get_analytics():
    err = auth_required()
    if err: return err
    conn = get_db()
    monthly = conn.execute('''
        SELECT strftime('%Y-%m', date) as month, type, SUM(amount) as total
        FROM transactions WHERE user_id=?
        GROUP BY month, type ORDER BY month ASC
    ''', (uid(),)).fetchall()
    by_category = conn.execute('''
        SELECT category, SUM(amount) as total
        FROM transactions WHERE user_id=? AND type='expense'
        GROUP BY category ORDER BY total DESC
    ''', (uid(),)).fetchall()
    inventory_cat = conn.execute('''
        SELECT category, COUNT(*) as count, SUM(quantity*price) as value
        FROM inventory WHERE user_id=? GROUP BY category
    ''', (uid(),)).fetchall()
    conn.close()
    return jsonify({
        "monthly": [dict(r) for r in monthly],
        "by_category": [dict(r) for r in by_category],
        "inventory_cat": [dict(r) for r in inventory_cat]
    })

if __name__ == '__main__':
    init_db()
    app.run(debug=True, port=5000)