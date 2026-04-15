# ================================================
#   بوت نيابة مأرب الذكي - نظام إدارة القوالب
#   قم بنسخ هذا الكود بالكامل
# ================================================

import telebot
import openai
import sqlite3
import os
import re
from datetime import datetime
from flask import Flask
from threading import Thread

# ------------------- 1. المفاتيح -------------------
TOKEN = os.environ.get('TELEGRAM_TOKEN')
OPENAI_KEY = os.environ.get('OPENAI_API_KEY')

bot = telebot.TeleBot(TOKEN)
openai.api_key = OPENAI_KEY

# ------------------- 2. قاعدة البيانات -------------------
conn = sqlite3.connect('niaba.db', check_same_thread=False)
c = conn.cursor()

# جدول القوالب (كل قالب له اسم ومحتوى)
c.execute('''CREATE TABLE IF NOT EXISTS templates (
    id INTEGER PRIMARY KEY,
    name TEXT UNIQUE,
    content TEXT
)''')

# جدول القضايا المحفوظة
c.execute('''CREATE TABLE IF NOT EXISTS cases (
    id INTEGER PRIMARY KEY,
    template_name TEXT,
    details TEXT,
    output TEXT,
    created_at TEXT
)''')
conn.commit()

# ------------------- 3. الذكاء الاصطناعي -------------------
def ai_fill_template(case_details, template_content):
    """تستخدم الذكاء الاصطناعي لملء القالب بناءً على تفاصيل القضية"""
    prompt = f"""
أنا عضو نيابة. لديّ هذا القالب القانوني:

---
{template_content}
---

والآن هذه هي تفاصيل القضية الجديدة (عامية أو غير منسقة):

---
{case_details}
---

أرجو منك أن تقوم بالمهمتين التاليتين:
1. استخرج من تفاصيل القضية المعلومات التالية: اسم المتهم، تاريخ الواقعة، وملخص الواقعة.
2. قم بملء القالب أعلاه بهذه المعلومات، وأخرج لي المستند القانوني النهائي كاملاً.
"""
    try:
        response = openai.ChatCompletion.create(
            model="gpt-3.5-turbo",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3
        )
        return response.choices[0].message.content
    except Exception as e:
        return f"⚠️ حدث خطأ في الاتصال بالذكاء الاصطناعي: {e}\n\n{template_content}"

# ------------------- 4. أوامر البوت -------------------
# أمر /start - القائمة الرئيسية
@bot.message_handler(commands=['start'])
def start(m):
    markup = telebot.types.ReplyKeyboardMarkup(row_width=2, resize_keyboard=True)
    markup.add('➕ إضافة قالب جديد', '📝 استخدام قالب لإصدار قرار')
    markup.add('📋 قائمة القوالب', '🗑️ حذف قالب')
    bot.send_message(m.chat.id, """
⚖️ **أهلاً بك في نظام النيابة الذكي** ⚖️

📌 **إدارة القوالب:**
➕ إضافة قالب جديد
📋 قائمة القوالب
🗑️ حذف قالب

📌 **إصدار القرارات:**
📝 استخدام قالب لإصدار قرار
""", reply_markup=markup)

# إضافة قالب جديد
@bot.message_handler(func=lambda m: m.text == '➕ إضافة قالب جديد')
def add_template(m):
    msg = bot.send_message(m.chat.id, "✏️ **أرسل القالب كاملاً** على شكل نص.\n\n📌 مثال: 'اسم القالب: قيد ووصف - سرقة\nالمحتوى: في القضية رقم {case_number}...'")
    bot.register_next_step_handler(msg, save_template)

def save_template(m):
    text = m.text
    if 'اسم القالب:' not in text or 'المحتوى:' not in text:
        bot.send_message(m.chat.id, "❌ الصيغة غير صحيحة. تأكد من كتابة 'اسم القالب:' و 'المحتوى:'")
        return
    # استخراج الاسم والمحتوى
    name = text.split('اسم القالب:')[1].split('المحتوى:')[0].strip()
    content = text.split('المحتوى:')[1].strip()
    try:
        c.execute("INSERT INTO templates (name, content) VALUES (?, ?)", (name, content))
        conn.commit()
        bot.send_message(m.chat.id, f"✅ تم حفظ القالب **{name}** بنجاح!")
    except:
        bot.send_message(m.chat.id, f"❌ فشل الحفظ. قد يكون القالب ' {name} ' موجوداً مسبقاً.")

# استخدام قالب لإصدار قرار
@bot.message_handler(func=lambda m: m.text == '📝 استخدام قالب لإصدار قرار')
def use_template(m):
    templates = c.execute("SELECT name FROM templates").fetchall()
    if not templates:
        bot.send_message(m.chat.id, "⚠️ لا توجد قوالب. أضف قالباً أولاً.")
        return
    markup = telebot.types.ReplyKeyboardMarkup(row_width=2, resize_keyboard=True)
    for t in templates:
        markup.add(t[0])
    markup.add('🔙 رجوع')
    bot.send_message(m.chat.id, "📂 **اختر القالب المناسب:**", reply_markup=markup)
    bot.register_next_step_handler(m, get_case_details)

def get_case_details(m):
    if m.text == '🔙 رجوع':
        start(m)
        return
    template_name = m.text
    bot.send_message(m.chat.id, f"✍️ **أرسل تفاصيل القضية** (المتهم، التاريخ، الواقعة):\n\nالقالب المختار: {template_name}")
    bot.register_next_step_handler(m, lambda msg: process_case(msg, template_name))

def process_case(m, template_name):
    case_details = m.text
    template_content = c.execute("SELECT content FROM templates WHERE name=?", (template_name,)).fetchone()
    if not template_content:
        bot.send_message(m.chat.id, "❌ خطأ: القالب غير موجود.")
        return
    bot.send_message(m.chat.id, "🧠 **جاري صياغة القرار بالذكاء الاصطناعي...**")
    final_doc = ai_fill_template(case_details, template_content[0])
    c.execute("INSERT INTO cases (template_name, details, output, created_at) VALUES (?, ?, ?, ?)",
              (template_name, case_details, final_doc, datetime.now().isoformat()))
    conn.commit()
    bot.send_message(m.chat.id, final_doc)
    bot.send_message(m.chat.id, "✅ **تم.** يمكنك إصدار قرار جديد أو الرجوع إلى القائمة الرئيسية بـ /start")

# قائمة القوالب
@bot.message_handler(func=lambda m: m.text == '📋 قائمة القوالب')
def list_templates(m):
    templates = c.execute("SELECT name FROM templates").fetchall()
    if not templates:
        bot.send_message(m.chat.id, "📭 لا توجد قوالب محفوظة.")
        return
    msg = "📋 **قائمة القوالب المحفوظة:**\n\n"
    for t in templates:
        msg += f"▪️ {t[0]}\n"
    bot.send_message(m.chat.id, msg)

# حذف قالب
@bot.message_handler(func=lambda m: m.text == '🗑️ حذف قالب')
def delete_template(m):
    templates = c.execute("SELECT name FROM templates").fetchall()
    if not templates:
        bot.send_message(m.chat.id, "⚠️ لا توجد قوالب لحذفها.")
        return
    markup = telebot.types.ReplyKeyboardMarkup(row_width=2, resize_keyboard=True)
    for t in templates:
        markup.add(t[0])
    markup.add('🔙 رجوع')
    bot.send_message(m.chat.id, "🗑️ **اختر القالب الذي تريد حذفه:**", reply_markup=markup)
    bot.register_next_step_handler(m, confirm_delete)

def confirm_delete(m):
    if m.text == '🔙 رجوع':
        start(m)
        return
    template_name = m.text
    c.execute("DELETE FROM templates WHERE name=?", (template_name,))
    conn.commit()
    bot.send_message(m.chat.id, f"✅ تم حذف القالب **{template_name}**.")

# ------------------- 5. تشغيل البوت على السحابة -------------------
app = Flask(__name__)
@app.route('/')
def home():
    return "بوت نيابة مأرب شغال 24 ساعة!"

@app.route('/health')
def health():
    return "OK"

def run_bot():
    bot.polling(none_stop=True)

if __name__ == "__main__":
    bot_thread = Thread(target=run_bot)
    bot_thread.start()
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)