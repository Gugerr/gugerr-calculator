

import sqlite3
import os
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    MessageHandler, ContextTypes, filters
)
TOKEN = os.environ["BOT_TOKEN"]
DB = "gugerr.db"
def db():
    conn = sqlite3.connect(DB)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            name TEXT,
            weight REAL,
            price REAL,
            quantity INTEGER
        )
    """)
    return conn

def menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("➕ Добавить изделие", callback_data="add")],
        [InlineKeyboardButton("📋 Мои изделия", callback_data="list")],
        [InlineKeyboardButton("🧮 Общий расчёт", callback_data="summary")]
    ])

def number(value):
    return float(value.replace(",", ".").replace(" ", ""))

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text(
        "💎 GUGERR CALCULATOR\n\nТвой ювелирный калькулятор готов к работе!",
        reply_markup=menu()
    )

async def show_list(chat, user_id):
    conn = db()
    rows = conn.execute(
        "SELECT id,name,weight,price,quantity FROM items WHERE user_id=?",
        (user_id,)
    ).fetchall()
    conn.close()

    if not rows:
        await chat.reply_text("Список изделий пока пуст.", reply_markup=menu())
        return

    for item_id, name, weight, price, qty in rows:
        total_weight = weight * qty
        total_price = total_weight * price
        text = (
            f"💍 {name}\n"
            f"Вес: {weight:g} г\n"
            f"Цена за грамм: {price:,.2f} ₽\n"
            f"Количество: {qty}\n"
            f"Общий вес: {total_weight:g} г\n"
            f"Стоимость: {total_price:,.2f} ₽"
        )
        keyboard = InlineKeyboardMarkup([[
            InlineKeyboardButton("✏️ Изменить", callback_data=f"edit:{item_id}"),
            InlineKeyboardButton("🗑 Удалить", callback_data=f"del:{item_id}")
        ]])
        await chat.reply_text(text, reply_markup=keyboard)

    await chat.reply_text("Главное меню:", reply_markup=menu())

async def show_summary(chat, user_id):
    conn = db()
    rows = conn.execute(
        "SELECT weight,price,quantity FROM items WHERE user_id=?",
        (user_id,)
    ).fetchall()
    conn.close()

    total_weight = sum(w*q for w,p,q in rows)
    total_price = sum(w*p*q for w,p,q in rows)

    await chat.reply_text(
        f"🧮 ИТОГОВЫЙ РАСЧЁТ GUGERR\n\n"
        f"Количество позиций: {len(rows)}\n"
        f"Общий вес: {total_weight:g} г\n"
        f"Общая сумма: {total_price:,.2f} ₽",
        reply_markup=menu()
    )

async def button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    data = query.data

    if data == "add":
        context.user_data["step"] = "name"
        context.user_data["mode"] = "add"
        context.user_data["draft"] = {}
        await query.message.reply_text("Введите название изделия:")

    elif data == "list":
        await show_list(query.message, user_id)

    elif data == "summary":
        await show_summary(query.message, user_id)

    elif data.startswith("del:"):
        item_id = int(data.split(":")[1])
        conn = db()
        conn.execute(
            "DELETE FROM items WHERE id=? AND user_id=?",
            (item_id, user_id)
        )
        conn.commit()
        conn.close()
        await query.message.reply_text("🗑 Изделие удалено.", reply_markup=menu())

    elif data.startswith("edit:"):
        item_id = int(data.split(":")[1])
        conn = db()
        item = conn.execute(
            "SELECT name,weight,price,quantity FROM items WHERE id=? AND user_id=?",
            (item_id, user_id)
        ).fetchone()
        conn.close()

        if item:
            context.user_data["step"] = "name"
            context.user_data["mode"] = "edit"
            context.user_data["edit_id"] = item_id
            context.user_data["draft"] = {}
            await query.message.reply_text(
                f"Редактирование изделия.\nСтарое название: {item[0]}\nВведите новое название:"
            )

async def message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    step = context.user_data.get("step")

    if not step:
        await update.message.reply_text(
            "Используйте кнопки меню:", reply_markup=menu()
        )
        return

    draft = context.user_data.setdefault("draft", {})
    value = update.message.text.strip()

    if step == "name":
        draft["name"] = value
        context.user_data["step"] = "weight"
        await update.message.reply_text("Введите вес одного изделия в граммах:")

    elif step == "weight":
        try:
            draft["weight"] = number(value)
            if draft["weight"] <= 0:
                raise ValueError()
        except ValueError:
            await update.message.reply_text(
                "Введите положительный вес, например 5.84"
            )
            return

        context.user_data["step"] = "price"
        await update.message.reply_text("Введите цену за грамм в рублях:")

    elif step == "price":
        try:
            draft["price"] = number(value)
            if draft["price"] <= 0:
                raise ValueError()
        except ValueError:
            await update.message.reply_text(
                "Введите положительную цену, например 7500"
            )
            return

        context.user_data["step"] = "quantity"
        await update.message.reply_text("Введите количество изделий:")

    elif step == "quantity":
        try:
            draft["quantity"] = int(value)
            if draft["quantity"] <= 0:
                raise ValueError()
        except ValueError:
            await update.message.reply_text(
                "Введите целое положительное число."
            )
            return

        conn = db()

        if context.user_data.get("mode") == "edit":
            conn.execute(
                """UPDATE items SET name=?,weight=?,price=?,quantity=?
                WHERE id=? AND user_id=?""",
                (
                    draft["name"], draft["weight"], draft["price"],
                    draft["quantity"], context.user_data["edit_id"],
                    update.effective_user.id
                )
            )
            result = "✅ Изделие обновлено!"
        else:
            conn.execute(
                """INSERT INTO items(user_id,name,weight,price,quantity)
                VALUES(?,?,?,?,?)""",
                (
                    update.effective_user.id, draft["name"],
                    draft["weight"], draft["price"], draft["quantity"]
                )
            )
            result = "✅ Изделие добавлено!"

        conn.commit()
        conn.close()

        total = draft["weight"] * draft["price"] * draft["quantity"]

        await update.message.reply_text(
            f"{result}\n\n💍 {draft['name']}\n"
            f"Общий вес: {draft['weight'] * draft['quantity']:g} г\n"
            f"Стоимость: {total:,.2f} ₽",
            reply_markup=menu()
        )
        context.user_data.clear()

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text(
        "Действие отменено.", reply_markup=menu()
    )

def main():
    db().close()

    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("cancel", cancel))
    app.add_handler(CallbackQueryHandler(button))
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, message)
    )

    print("GUGERR Calculator запущен")
    app.run_polling()

if __name__ == "__main__":
    main()
