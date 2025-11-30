#!/usr/bin/env python3
import os
import asyncio
import sqlite3
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes, MessageHandler, filters
from telethon import TelegramClient
from telethon.sessions import StringSession
from telethon.errors import SessionPasswordNeededError
import secrets
import datetime

# Конфигурация
BOT_TOKEN = "8546210921:AAEZkGZhgFlvizXPcB8un7S-5HU7WjqQoLI"
ADMIN_IDS = [6447903143]
API_ID = 30887575
API_HASH = "505247fc541216e485c879fd8508bc5b"
WEB_APP_URL = "https://your-domain.com"

class MailingBot:
    def __init__(self):
        self.db_path = "mailing_bot.db"
        self.init_db()
        
    def init_db(self):
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        
        c.execute('''CREATE TABLE IF NOT EXISTS users
                    (user_id INTEGER PRIMARY KEY, username TEXT, phone TEXT, 
                     session_string TEXT, password TEXT, is_active INTEGER DEFAULT 0,
                     created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
        
        c.execute('''CREATE TABLE IF NOT EXISTS promo_codes
                    (code TEXT PRIMARY KEY, used_by INTEGER, used_at TIMESTAMP,
                     FOREIGN KEY(used_by) REFERENCES users(user_id))''')
        
        conn.commit()
        conn.close()
    
    def add_promo_code(self, code):
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        try:
            c.execute("INSERT INTO promo_codes (code) VALUES (?)", (code,))
            conn.commit()
            return True
        except:
            return False
        finally:
            conn.close()
    
    def use_promo_code(self, code, user_id):
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute("SELECT * FROM promo_codes WHERE code = ? AND used_by IS NULL", (code,))
        promo = c.fetchone()
        if promo:
            c.execute("UPDATE promo_codes SET used_by = ?, used_at = CURRENT_TIMESTAMP WHERE code = ?", 
                     (user_id, code))
            c.execute("UPDATE users SET is_active = 1 WHERE user_id = ?", (user_id,))
            conn.commit()
            conn.close()
            return True
        conn.close()
        return False
    
    def save_user_session(self, user_id, phone, session_string, password=None):
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute('''INSERT OR REPLACE INTO users 
                    (user_id, phone, session_string, password, is_active) 
                    VALUES (?, ?, ?, ?, 1)''',
                 (user_id, phone, session_string, password))
        conn.commit()
        conn.close()

bot = MailingBot()
application = Application.builder().token(BOT_TOKEN).build()

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    user_id = user.id
    
    # Проверяем есть ли у пользователя аккаунт
    conn = sqlite3.connect(bot.db_path)
    c = conn.cursor()
    c.execute("SELECT is_active FROM users WHERE user_id = ?", (user_id,))
    user_data = c.fetchone()
    conn.close()
    
    if user_data and user_data[0]:
        # Уже есть аккаунт - показываем меню рассылки
        keyboard = [
            [InlineKeyboardButton("🚀 Начать рассылку", callback_data="start_mailing")],
            [InlineKeyboardButton("🌐 Web версия", callback_data="web_version")],
            [InlineKeyboardButton("⚙️ Настройки", callback_data="settings")]
        ]
        message = "✅ Аккаунт подключен! Выберите действие:"
    else:
        # Нет аккаунта - предлагаем подключить
        keyboard = [
            [InlineKeyboardButton("🔗 Подключить аккаунт", callback_data="connect_account")],
            [InlineKeyboardButton("🎫 Промокод", callback_data="promo_code")]
        ]
        message = "🤖 Добро пожаловать! Подключите аккаунт для начала работы."
    
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(message, reply_markup=reply_markup)

async def connect_account(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    context.user_data['registration_step'] = 'phone'
    
    keyboard = [[InlineKeyboardButton("🔙 Назад", callback_data="back_to_main")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(
        "🔗 **Подключение аккаунта**\n\n"
        "Введите ваш номер телефона в формате:\n"
        "`+79123456789`",
        reply_markup=reply_markup,
        parse_mode='Markdown'
    )

async def handle_registration(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.message.from_user.id
    text = update.message.text
    
    if context.user_data.get('registration_step') == 'phone':
        # Сохраняем номер и запрашиваем код
        context.user_data['phone'] = text
        context.user_data['registration_step'] = 'code'
        
        # Отправляем код через Telethon
        try:
            client = TelegramClient(StringSession(), API_ID, API_HASH)
            await client.connect()
            await client.send_code_request(text)
            await client.disconnect()
            
            await update.message.reply_text(
                "📲 **Код отправлен!**\n\n"
                "Введите код из Telegram:"
            )
        except Exception as e:
            await update.message.reply_text(f"❌ Ошибка: {e}")
            context.user_data.clear()
            
    elif context.user_data.get('registration_step') == 'code':
        # Пробуем войти с кодом
        phone = context.user_data.get('phone')
        code = text
        
        try:
            client = TelegramClient(StringSession(), API_ID, API_HASH)
            await client.connect()
            
            try:
                await client.sign_in(phone=phone, code=code)
                me = await client.get_me()
                
                # Успешный вход
                session_string = client.session.save()
                bot.save_user_session(user_id, phone, session_string)
                
                await update.message.reply_text(
                    f"✅ **Аккаунт подключен!**\n\n"
                    f"👤 Имя: {me.first_name}\n"
                    f"📞 Телефон: {me.phone}\n\n"
                    f"Теперь вы можете начать рассылку!",
                    reply_markup=InlineKeyboardMarkup([
                        [InlineKeyboardButton("🚀 Начать рассылку", callback_data="start_mailing")]
                    ])
                )
                
            except SessionPasswordNeededError:
                context.user_data['registration_step'] = 'password'
                context.user_data['client'] = client
                await update.message.reply_text("🔐 Введите пароль 2FA:")
                return
                
            await client.disconnect()
            context.user_data.clear()
            
        except Exception as e:
            await update.message.reply_text(f"❌ Ошибка входа: {e}")
            context.user_data.clear()
            
    elif context.user_data.get('registration_step') == 'password':
        # Ввод пароля 2FA
        password = text
        client = context.user_data.get('client')
        
        try:
            await client.sign_in(password=password)
            me = await client.get_me()
            
            session_string = client.session.save()
            bot.save_user_session(user_id, context.user_data['phone'], session_string, password)
            
            await update.message.reply_text(
                f"✅ **Аккаунт подключен!**\n\n"
                f"👤 Имя: {me.first_name}\n"
                f"📞 Телефон: {me.phone}\n\n"
                f"Теперь вы можете начать рассылку!",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🚀 Начать рассылку", callback_data="start_mailing")]
                ])
            )
            
            await client.disconnect()
            context.user_data.clear()
            
        except Exception as e:
            await update.message.reply_text(f"❌ Ошибка пароля: {e}")
            context.user_data.clear()

async def start_mailing(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    user_id = query.from_user.id
    
    # Проверяем есть ли аккаунт
    conn = sqlite3.connect(bot.db_path)
    c = conn.cursor()
    c.execute("SELECT is_active FROM users WHERE user_id = ?", (user_id,))
    user_data = c.fetchone()
    conn.close()
    
    if not user_data or not user_data[0]:
        keyboard = [[InlineKeyboardButton("🔗 Подключить аккаунт", callback_data="connect_account")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text("❌ Сначала подключите аккаунт!", reply_markup=reply_markup)
        return
    
    web_app_url = f"{WEB_APP_URL}/dashboard?user_id={user_id}"
    web_app_button = InlineKeyboardButton("🌐 Открыть Web App", web_app=WebAppInfo(url=web_app_url))
    
    keyboard = [
        [web_app_button],
        [InlineKeyboardButton("🔙 Назад", callback_data="back_to_main")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(
        "📤 **Настройка рассылки**\n\n"
        "Для настройки рассылки используйте Web App:",
        reply_markup=reply_markup
    )

async def web_version(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    user_id = query.from_user.id
    web_app_url = f"{WEB_APP_URL}/dashboard?user_id={user_id}"
    
    keyboard = [[InlineKeyboardButton("🔙 Назад", callback_data="back_to_main")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(
        f"🌐 **Web версия**\n\n"
        f"Доступна по ссылке:\n{web_app_url}",
        reply_markup=reply_markup
    )

# ... остальные обработчики кнопок (promo_code, settings, back_to_main) остаются такими же

# Регистрация обработчиков
application.add_handler(CommandHandler("start", start))
application.add_handler(CallbackQueryHandler(connect_account, pattern="connect_account"))
application.add_handler(CallbackQueryHandler(start_mailing, pattern="start_mailing"))
application.add_handler(CallbackQueryHandler(web_version, pattern="web_version"))
application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_registration))

if __name__ == "__main__":
    application.run_polling()