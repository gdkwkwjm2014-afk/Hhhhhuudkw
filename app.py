#!/usr/bin/env python3
from flask import Flask, render_template, request, jsonify, session
import sqlite3
import os
import json
from datetime import datetime

app = Flask(__name__)
app.secret_key = 'your-secret-key-here'

def get_db_connection():
    conn = sqlite3.connect('mailing_bot.db')
    conn.row_factory = sqlite3.Row
    return conn

@app.route('/')
def index():
    user_id = request.args.get('user_id')
    if user_id:
        # Проверяем есть ли у пользователя аккаунт
        conn = get_db_connection()
        user = conn.execute('SELECT * FROM users WHERE user_id = ? AND is_active = 1', (user_id,)).fetchone()
        conn.close()
        
        if user:
            return render_template('dashboard.html', user_id=user_id)
    
    # Если нет аккаунта - просим подключить через бота
    return render_template('no_account.html')

@app.route('/dashboard')
def dashboard():
    user_id = request.args.get('user_id')
    if not user_id:
        return "❌ User ID не указан", 400
    
    # Проверяем есть ли аккаунт
    conn = get_db_connection()
    user = conn.execute('SELECT * FROM users WHERE user_id = ? AND is_active = 1', (user_id,)).fetchone()
    conn.close()
    
    if not user:
        return render_template('no_account.html')
    
    return render_template('dashboard.html', user_id=user_id)

@app.route('/api/mailing/setup', methods=['POST'])
def setup_mailing():
    data = request.json
    user_id = data.get('user_id')
    text = data.get('text')
    duration = data.get('duration')
    chats = data.get('chats', '')
    
    if not user_id:
        return jsonify({'status': 'error', 'message': 'User ID не указан'})
    
    # Сохраняем настройки рассылки
    mailing_data = {
        'user_id': user_id,
        'text': text,
        'duration': duration,
        'chats': chats,
        'created_at': datetime.now().isoformat()
    }
    
    with open(f'mailing_{user_id}.json', 'w') as f:
        json.dump(mailing_data, f)
    
    return jsonify({
        'status': 'success',
        'message': f'Рассылка настроена! Текст: {text[:50]}...'
    })

@app.route('/api/user/info')
def user_info():
    user_id = request.args.get('user_id')
    if not user_id:
        return jsonify({'status': 'error'})
    
    conn = get_db_connection()
    user = conn.execute('SELECT * FROM users WHERE user_id = ? AND is_active = 1', (user_id,)).fetchone()
    conn.close()
    
    if user:
        return jsonify({
            'status': 'success',
            'phone': user['phone'],
            'has_account': True
        })
    else:
        return jsonify({'status': 'error', 'has_account': False})

if __name__ == '__main__':
    os.makedirs('templates', exist_ok=True)
    port = int(os.environ.get("PORT", 5000))
    app.run(host='0.0.0.0', port=port, debug=True)