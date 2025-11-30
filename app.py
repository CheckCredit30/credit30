from flask import Flask, request, jsonify, session, send_from_directory
from flask_cors import CORS
import sqlite3
from datetime import datetime
import os

app = Flask(__name__, static_folder="static")
app.secret_key = "mysecretkey"
CORS(app, supports_credentials=True)

DATABASE = "customers.db"

def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    cur = conn.cursor()
    # create tables if not exist
    cur.execute('''
    CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE,
        password TEXT
    )''')
    cur.execute('''
    CREATE TABLE IF NOT EXISTS customers(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        phone TEXT,
        address TEXT,
        loan_date TEXT,
        total_install INTEGER DEFAULT 0,
        months_paid INTEGER DEFAULT 0,
        last_search TEXT,
        search_count INTEGER DEFAULT 0,
        loan_amount REAL DEFAULT 0,
        paid_amount REAL DEFAULT 0
    )''')
    # ensure admin exists
    cur.execute('INSERT OR IGNORE INTO users(username,password) VALUES(?,?)', ('admin','1234'))
    conn.commit()
    conn.close()

# run migration / init
init_db()

def require_login(func):
    def wrapper(*args, **kwargs):
        if 'user' not in session:
            return jsonify({'error':'Unauthorized'}),401
        return func(*args, **kwargs)
    wrapper.__name__ = func.__name__
    return wrapper

@app.route('/login', methods=['POST'])
def login():
    data = request.json
    username = data.get('username')
    password = data.get('password')
    conn = get_db()
    cur = conn.cursor()
    cur.execute('SELECT * FROM users WHERE username=? AND password=?', (username, password))
    u = cur.fetchone()
    conn.close()
    if u:
        session['user'] = username
        return jsonify({'message':'Login success'})
    return jsonify({'error':'Invalid credentials'}),401

@app.route('/logout', methods=['POST'])
def logout():
    session.clear()
    return jsonify({'message':'Logged out'})

# create
@app.route('/customers', methods=['POST'])
@require_login
def add_customer():
    data = request.json
    name = data.get('name')
    phone = data.get('phone')
    address = data.get('address')
    loan_date = data.get('loan_date')
    total_install = int(data.get('total_install') or 0)
    months_paid = int(data.get('months_paid') or 0)
    loan_amount = float(data.get('loan_amount') or 0)
    paid_amount = float(data.get('paid_amount') or 0)
    conn = get_db()
    cur = conn.cursor()
    cur.execute('INSERT INTO customers(name,phone,address,loan_date,total_install,months_paid,last_search,search_count,loan_amount,paid_amount) VALUES (?,?,?,?,?,?,?,?,?,?)',
                (name, phone, address, loan_date, total_install, months_paid, None, 0, loan_amount, paid_amount))
    conn.commit()
    conn.close()
    return jsonify({'message':'Customer added'}),201

# list (search supports ?search=)
@app.route('/customers', methods=['GET'])
@require_login
def list_customers():
    q = request.args.get('search','')
    conn = get_db()
    cur = conn.cursor()
    cur.execute('SELECT * FROM customers WHERE name LIKE ? OR phone LIKE ? ORDER BY id DESC', (f'%{q}%', f'%{q}%'))
    rows = cur.fetchall()
    conn.close()

    out = []
    for r in rows:
        remaining_amount = (r['loan_amount'] or 0) - (r['paid_amount'] or 0)
        remaining_installments = (r['total_install'] or 0) - (r['months_paid'] or 0)
        out.append({
            **dict(r),
            'remaining_amount': remaining_amount,
            'remaining_installments': remaining_installments
        })
    return jsonify(out)

# get single (also updates last_search & search_count)
@app.route('/customer/<int:cust_id>', methods=['GET'])
@require_login
def get_customer(cust_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute('SELECT * FROM customers WHERE id=?', (cust_id,))
    row = cur.fetchone()
    if not row:
        conn.close()
        return jsonify({'error':'Not found'}),404
    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    cur.execute('UPDATE customers SET last_search=?, search_count = search_count + 1 WHERE id=?', (now, cust_id))
    conn.commit()
    cur.execute('SELECT * FROM customers WHERE id=?', (cust_id,))
    updated = cur.fetchone()
    conn.close()

    remaining_amount = (updated['loan_amount'] or 0) - (updated['paid_amount'] or 0)
    remaining_installments = (updated['total_install'] or 0) - (updated['months_paid'] or 0)
    obj = dict(updated)
    obj['remaining_amount'] = remaining_amount
    obj['remaining_installments'] = remaining_installments
    return jsonify(obj)

# update
@app.route('/customer/<int:cust_id>', methods=['PUT'])
@require_login
def update_customer(cust_id):
    data = request.json
    conn = get_db()
    cur = conn.cursor()
    cur.execute('UPDATE customers SET name=?, phone=?, address=?, loan_date=?, total_install=?, months_paid=?, loan_amount=?, paid_amount=? WHERE id=?',
                (data.get('name'), data.get('phone'), data.get('address'), data.get('loan_date'),
                 int(data.get('total_install') or 0), int(data.get('months_paid') or 0), float(data.get('loan_amount') or 0), float(data.get('paid_amount') or 0), cust_id))
    conn.commit()
    conn.close()
    return jsonify({'message':'Updated'})

# delete
@app.route('/customer/<int:cust_id>', methods=['DELETE'])
@require_login
def delete_customer(cust_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute('DELETE FROM customers WHERE id=?', (cust_id,))
    conn.commit()
    conn.close()
    return jsonify({'message':'Deleted'})

@app.route('/')
def home():
    return send_from_directory('static', 'login.html')

@app.route('/dashboard')
def dashboard():
    if 'user' not in session:
        return send_from_directory('static','login.html')
    return send_from_directory('static','dashboard.html')

@app.route('/results')
def results_page():
    if 'user' not in session:
        return send_from_directory('static','login.html')
    return send_from_directory('static','results.html')

@app.route('/detail')
def detail_page():
    if 'user' not in session:
        return send_from_directory('static','login.html')
    return send_from_directory('static','detail.html')

if __name__ == '__main__':
    app.run(debug=True)
