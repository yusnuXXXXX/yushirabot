import asyncio
import aiosqlite
from aiogram import Bot, Dispatcher, F
from aiogram.types import (
    Message, CallbackQuery,
    InlineKeyboardMarkup, InlineKeyboardButton,
    FSInputFile
)
from aiogram.filters import CommandStart, Command

# ================= CONFIG =================
BOT_TOKEN = "8243755667:AAHrpxZ9SgIALolf04E23CYmMlIpVHXW3ZQ"
OWNER_ID = 8435507894
DB_NAME = "database.db"

bot = Bot(BOT_TOKEN)
dp = Dispatcher()

# ================= DATABASE =================
async def init_db():
    async with aiosqlite.connect(DB_NAME) as db:
        await db.executescript("""
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            active INTEGER DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS durations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER,
            days INTEGER,
            price INTEGER
        );

        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            product TEXT,
            days INTEGER,
            price INTEGER,
            status TEXT
        );

        CREATE TABLE IF NOT EXISTS accounts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product TEXT,
            username TEXT,
            password TEXT,
            status TEXT DEFAULT 'ready'
        );
        """)
        await db.commit()

# ================= USER =================
@dp.message(CommandStart())
async def start(message: Message):
    if message.chat.type != "private":
        return

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🛍 List Produk", callback_data="list_produk")],
        [InlineKeyboardButton(text="📌 Cara Order", callback_data="cara_order")]
    ])

    await message.answer(
        "🎀🐩 **Yushira Store**\n\n"
        "Premium Apps & Services\n"
        "Fast • Safe • Trusted",
        reply_markup=kb
    )

@dp.callback_query(F.data == "cara_order")
async def cara_order(call: CallbackQuery):
    await call.message.answer(
        "📌 **Cara Order**\n"
        "1. Pilih produk\n"
        "2. Pilih durasi\n"
        "3. Transfer via QRIS\n"
        "4. Upload bukti\n"
        "5. Tunggu konfirmasi"
    )

@dp.callback_query(F.data == "list_produk")
async def list_produk(call: CallbackQuery):
    async with aiosqlite.connect(DB_NAME) as db:
        cur = await db.execute("SELECT id, name FROM products WHERE active=1")
        rows = await cur.fetchall()

    if not rows:
        await call.message.answer("❌ Produk belum tersedia")
        return

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=name, callback_data=f"produk_{pid}")]
            for pid, name in rows
        ]
    )

    await call.message.answer("🌷 **Pilih Produk**", reply_markup=kb)

@dp.callback_query(F.data.startswith("produk_"))
async def pilih_durasi(call: CallbackQuery):
    pid = call.data.split("_")[1]

    async with aiosqlite.connect(DB_NAME) as db:
        cur = await db.execute(
            "SELECT days, price FROM durations WHERE product_id=?",
            (pid,)
        )
        durations = await cur.fetchall()

    if not durations:
        await call.message.answer("❌ Durasi belum diatur admin")
        return

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"{days} Hari — Rp{price}",
                    callback_data=f"durasi_{pid}_{days}_{price}"
                )
            ]
            for days, price in durations
        ]
    )

    await call.message.answer("⏳ **Pilih Durasi**", reply_markup=kb)

@dp.callback_query(F.data.startswith("durasi_"))
async def invoice(call: CallbackQuery):
    _, pid, days, price = call.data.split("_")

    async with aiosqlite.connect(DB_NAME) as db:
        cur = await db.execute("SELECT name FROM products WHERE id=?", (pid,))
        product = (await cur.fetchone())[0]

        await db.execute(
            "INSERT INTO orders (user_id, product, days, price, status) "
            "VALUES (?, ?, ?, ?, 'WAIT')",
            (call.from_user.id, product, int(days), int(price))
        )
        await db.commit()

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Sudah Transfer", callback_data="sudah_tf")]
    ])

    await call.message.answer_photo(
        FSInputFile("qris.jpg"),
        caption=(
            "🧾 **INVOICE**\n"
            f"Produk : {product}\n"
            f"Durasi : {days} Hari\n"
            f"Harga  : Rp{price}"
        ),
        reply_markup=kb
    )

@dp.callback_query(F.data == "sudah_tf")
async def sudah_tf(call: CallbackQuery):
    await call.message.answer("📤 Silakan kirim **foto bukti transfer**")

@dp.message(F.photo)
async def bukti_tf(message: Message):
    async with aiosqlite.connect(DB_NAME) as db:
        cur = await db.execute(
            "SELECT id FROM orders WHERE user_id=? AND status='WAIT' "
            "ORDER BY id DESC LIMIT 1",
            (message.from_user.id,)
        )
        order = await cur.fetchone()

    if not order:
        return

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Dana Masuk", callback_data=f"ok_{order[0]}")],
        [InlineKeyboardButton(text="❌ Belum Masuk", callback_data=f"no_{order[0]}")]
    ])

    await bot.send_photo(
        OWNER_ID,
        message.photo[-1].file_id,
        caption=f"📥 **ORDER #{order[0]}**\nUser: @{message.from_user.username}",
        reply_markup=kb
    )

# ================= OWNER =================
@dp.callback_query(F.data.startswith("ok_"))
async def konfirmasi_ok(call: CallbackQuery):
    order_id = call.data.split("_")[1]

    async with aiosqlite.connect(DB_NAME) as db:
        cur = await db.execute(
            "SELECT user_id, product FROM orders WHERE id=?",
            (order_id,)
        )
        user_id, product = await cur.fetchone()

        cur = await db.execute(
            "SELECT id, username, password FROM accounts "
            "WHERE product=? AND status='ready' LIMIT 1",
            (product,)
        )
        acc = await cur.fetchone()

        if not acc:
            await call.answer("❌ STOK KOSONG", show_alert=True)
            return

        await db.execute("UPDATE accounts SET status='used' WHERE id=?", (acc[0],))
        await db.execute("UPDATE orders SET status='DONE' WHERE id=?", (order_id,))
        await db.commit()

    await bot.send_message(
        user_id,
        f"🎉 **AKUN PREMIUM**\n\nUsername: `{acc[1]}`\nPassword: `{acc[2]}`",
        parse_mode="Markdown"
    )

    await call.answer("✅ Order selesai")

# ================= ADMIN =================
@dp.message(Command("admin"))
async def admin(message: Message):
    if message.from_user.id != OWNER_ID:
        return
    await message.answer(
        "🔐 **ADMIN PANEL**\n\n"
        "/add_produk <nama>\n"
        "/add_durasi <product_id> <hari> <harga>\n"
        "/add_akun <produk> <user> <pass>"
    )

@dp.message(Command("add_produk"))
async def add_produk(message: Message):
    if message.from_user.id != OWNER_ID:
        return
    name = message.text.replace("/add_produk ", "")
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("INSERT INTO products (name) VALUES (?)", (name,))
        await db.commit()
    await message.answer("✅ Produk ditambahkan")

@dp.message(Command("add_durasi"))
async def add_durasi(message: Message):
    if message.from_user.id != OWNER_ID:
        return
    _, pid, days, price = message.text.split()
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            "INSERT INTO durations (product_id, days, price) VALUES (?, ?, ?)",
            (pid, days, price)
        )
        await db.commit()
    await message.answer("✅ Durasi ditambahkan")

@dp.message(Command("add_akun"))
async def add_akun(message: Message):
    if message.from_user.id != OWNER_ID:
        return
    _, product, user, pw = message.text.split()
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            "INSERT INTO accounts (product, username, password) VALUES (?, ?, ?)",
            (product, user, pw)
        )
        await db.commit()
    await message.answer("✅ Akun masuk stok")

# ================= RUN =================
async def main():
    await init_db()
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())