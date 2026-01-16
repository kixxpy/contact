import sqlite3
from datetime import datetime, timedelta

def init_db():
    conn = sqlite3.connect('bot.db')
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            phone_number TEXT,
            subscription_type TEXT DEFAULT 'none',  -- 'none', 'single', '2d', '7d'
            subscription_until TEXT,
            payment_status TEXT DEFAULT 'none',     -- 'none', 'pending', 'approved'
            message_ids TEXT                        -- JSON строка: "[123, 124, 125]"
        )
    ''')
    conn.commit()
    conn.close()

def get_user(user_id):
    conn = sqlite3.connect('bot.db')
    c = conn.cursor()
    c.execute('SELECT * FROM users WHERE user_id = ?', (user_id,))
    row = c.fetchone()
    conn.close()
    if row:
        return {
            'user_id': row[0],
            'phone_number': row[1],
            'subscription_type': row[2],
            'subscription_until': row[3],
            'payment_status': row[4],
            'message_ids': eval(row[5]) if row[5] else []
        }
    return None

def save_user(user_data):
    conn = sqlite3.connect('bot.db')
    c = conn.cursor()
    # Получаем существующие данные пользователя, если есть
    existing = get_user(user_data.get('user_id'))
    if existing:
        # Обновляем только переданные поля
        user_data = {**existing, **user_data}
    
    c.execute('''
        INSERT OR REPLACE INTO users
        (user_id, phone_number, subscription_type, subscription_until, payment_status, message_ids)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', (
        user_data.get('user_id'),
        user_data.get('phone_number'),
        user_data.get('subscription_type', 'none'),
        user_data.get('subscription_until'),
        user_data.get('payment_status', 'none'),
        str(user_data.get('message_ids', []))
    ))
    conn.commit()
    conn.close()

def set_payment_pending(user_id, phone):
    user = get_user(user_id) or {'user_id': user_id}
    user.update({
        'phone_number': phone,
        'payment_status': 'pending'
    })
    save_user(user)

def approve_user(user_id, plan='single'):
    user = get_user(user_id)
    if not user:
        return False
    now = datetime.now()
    sub_until = None
    if plan == '2d':
        sub_until = (now + timedelta(days=2)).isoformat()
        sub_type = '2d'
    elif plan == '7d':
        sub_until = (now + timedelta(days=7)).isoformat()
        sub_type = '7d'
    else:
        sub_type = 'single'  # одноразовый просмотр
    user.update({
        'payment_status': 'approved',
        'subscription_type': sub_type,
        'subscription_until': sub_until
    })
    save_user(user)
    return True