"""Salomnyeong: TOPIK testlari, podkast, materiallar va kartochkalar boti."""
import asyncio
import os
import random
import sqlite3
import time

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton as B,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
)

TOKEN = os.environ["BOT_TOKEN"]
ADMIN = int(os.getenv("ADMIN_ID", "0"))

db = sqlite3.connect(os.getenv("DB_PATH", "bot.db"))
db.executescript("""
CREATE TABLE IF NOT EXISTS items(id INTEGER PRIMARY KEY, kind TEXT, title TEXT, ftype TEXT, fid TEXT);
CREATE TABLE IF NOT EXISTS tests(id INTEGER PRIMARY KEY, title TEXT, minutes INT, answers TEXT);
CREATE TABLE IF NOT EXISTS tfiles(test_id INT, ftype TEXT, fid TEXT);
CREATE TABLE IF NOT EXISTS sets(id INTEGER PRIMARY KEY, uid INT, title TEXT);
CREATE TABLE IF NOT EXISTS cards(id INTEGER PRIMARY KEY, set_id INT, front TEXT, back TEXT);
""")
dp = Dispatcher()
state = {}  # foydalanuvchi hozir nima qilyapti

TESTS, POD, FILES, CARDS = "📝 TOPIK testlari", "🎧 Podkast", "📁 Materiallar", "🗂 Kartochkalar"
MENU = ReplyKeyboardMarkup(resize_keyboard=True, keyboard=[
    [KeyboardButton(text=TESTS), KeyboardButton(text=POD)],
    [KeyboardButton(text=FILES), KeyboardButton(text=CARDS)]])


def kb(*rows):
    return InlineKeyboardMarkup(inline_keyboard=[
        [B(text=t, callback_data=d) for t, d in row] for row in rows])


def run(sql, *args):
    cur = db.execute(sql, args)
    db.commit()
    return cur


def rows(sql, *args):
    return db.execute(sql, args).fetchall()


def get_file(m: Message):
    for kind in ("document", "video", "audio", "voice"):
        obj = getattr(m, kind)
        if obj:
            return kind, obj.file_id
    if m.photo:
        return "photo", m.photo[-1].file_id
    return None


async def send_file(m: Message, ftype, fid, caption=None):
    await getattr(m, "answer_" + ftype)(fid, caption=caption)


@dp.message(CommandStart())
async def start(m: Message, command: CommandObject):
    state.pop(m.from_user.id, None)
    arg = command.args or ""
    if arg.startswith("set_") and arg[4:].isdigit():
        src = rows("SELECT title, uid FROM sets WHERE id=?", int(arg[4:]))
        if src and src[0][1] != m.from_user.id:
            new = run("INSERT INTO sets(uid,title) VALUES(?,?)", m.from_user.id, src[0][0]).lastrowid
            run("INSERT INTO cards(set_id,front,back) SELECT ?,front,back FROM cards WHERE set_id=?",
                new, int(arg[4:]))
            await m.answer(f"«{src[0][0]}» seti sizga qo‘shildi.")
    await m.answer("안녕하세요! Bo‘limni tanlang.", reply_markup=MENU)


@dp.message(Command("id"))
async def my_id(m: Message):
    await m.answer(f"Sizning ID: {m.from_user.id}")


@dp.message(Command("admin"))
async def admin(m: Message):
    if m.from_user.id != ADMIN:
        return await m.answer("Bu bo‘lim faqat admin uchun.")
    await m.answer("Nima qo‘shamiz?", reply_markup=kb(
        [("➕ TOPIK test", "adm:test")],
        [("➕ Podkast", "adm:pod"), ("➕ Material", "adm:file")]))


@dp.message(Command("done"))
async def done(m: Message):
    s = state.get(m.from_user.id)
    if m.from_user.id != ADMIN or not s or s["step"] != "tfiles":
        return
    if not s["files"]:
        return await m.answer("Avval kamida bitta fayl yuboring.")
    tid = run("INSERT INTO tests(title,minutes,answers) VALUES(?,?,?)",
              s["title"], s["minutes"], s["answers"]).lastrowid
    for ftype, fid in s["files"]:
        run("INSERT INTO tfiles VALUES(?,?,?)", tid, ftype, fid)
    del state[m.from_user.id]
    await m.answer("Test saqlandi ✅", reply_markup=MENU)


@dp.message(F.text.in_({TESTS, POD, FILES, CARDS}))
async def section(m: Message):
    state.pop(m.from_user.id, None)
    if m.text == CARDS:
        return await show_sets(m, m.from_user.id)
    if m.text == TESTS:
        found = rows("SELECT id,title FROM tests ORDER BY id DESC")
        prefix = "t"
    else:
        found = rows("SELECT id,title FROM items WHERE kind=? ORDER BY id DESC",
                     "pod" if m.text == POD else "file")
        prefix = "i"
    if not found:
        return await m.answer("Hozircha bo‘sh.")
    await m.answer(m.text, reply_markup=kb(*[[(t, f"{prefix}:{i}")] for i, t in found[:90]]))


async def show_sets(m: Message, uid):
    found = rows("SELECT id,title FROM sets WHERE uid=?", uid)
    await m.answer("Sizning setlaringiz:" if found else "Hali set yo‘q.", reply_markup=kb(
        *[[(t, f"s:{i}")] for i, t in found[:90]], [("➕ Yangi set", "new")]))


async def show_card(m: Message, s):
    if not s["queue"]:
        return await m.answer("Barakalla! Hamma kartochkani yodladingiz 🎉")
    await m.answer(s["queue"][0][0], reply_markup=kb([("🔄 Javobni ko‘rish", "flip")]))


async def ask_quiz(m: Message, s):
    if not s["queue"]:
        return await m.answer(f"Natija: {s['score']} / {len(s['all'])}")
    front, back = s["queue"][0]
    wrong = list({b for _, b in s["all"] if b != back})
    s["opts"] = random.sample(wrong, min(3, len(wrong))) + [back]
    random.shuffle(s["opts"])
    s["n"] += 1
    await m.answer(front, reply_markup=kb(
        *[[(o[:60], f"q:{s['n']}:{i}")] for i, o in enumerate(s["opts"])]))


@dp.callback_query()
async def click(c: CallbackQuery):
    await c.answer()
    uid, m = c.from_user.id, c.message
    act, _, arg = c.data.partition(":")
    s = state.get(uid, {})

    if act == "adm" and uid == ADMIN:
        if arg == "test":
            state[uid] = {"step": "ttitle"}
            await m.answer("Test nomi va daqiqasi.\nMasalan: 102-test Listening | 60")
        else:
            state[uid] = {"step": "item", "kind": arg}
            await m.answer("Fayl, audio yoki video yuboring. Izohiga (caption) nomini yozing.")
    elif act == "rm" and uid == ADMIN:
        table, i = arg.split(":")
        if table == "t":
            run("DELETE FROM tests WHERE id=?", i)
            run("DELETE FROM tfiles WHERE test_id=?", i)
        else:
            run("DELETE FROM items WHERE id=?", i)
        await m.answer("O‘chirildi.")
    elif act == "i":
        for title, ftype, fid in rows("SELECT title,ftype,fid FROM items WHERE id=?", arg):
            await send_file(m, ftype, fid, title)
            if uid == ADMIN:
                await m.answer("Admin:", reply_markup=kb([("🗑 O‘chirish", f"rm:i:{arg}")]))
    elif act == "t":
        for title, minutes, answers in rows("SELECT title,minutes,answers FROM tests WHERE id=?", arg):
            for ftype, fid in rows("SELECT ftype,fid FROM tfiles WHERE test_id=?", arg):
                await send_file(m, ftype, fid)
            state[uid] = {"step": "solve", "answers": answers, "minutes": minutes, "start": time.time()}
            await m.answer(f"{title}: {len(answers)} savol, {minutes} daqiqa.\n"
                           "Javoblarni bitta xabarda yuboring, masalan: 13242…")
            if uid == ADMIN:
                await m.answer("Admin:", reply_markup=kb([("🗑 O‘chirish", f"rm:t:{arg}")]))
    elif act == "new":
        state[uid] = {"step": "stitle"}
        await m.answer("Set nomini yozing.")
    elif act in ("s", "learn", "quiz", "add", "del", "share"):
        own = rows("SELECT title FROM sets WHERE id=? AND uid=?", arg, uid)
        if not own:
            return await m.answer("Set topilmadi.")
        cards = rows("SELECT front,back FROM cards WHERE set_id=?", arg)
        if act == "s":
            await m.answer(f"{own[0][0]}: {len(cards)} ta karta", reply_markup=kb(
                [("🃏 Yodlash", f"learn:{arg}"), ("✅ Test", f"quiz:{arg}")],
                [("➕ So‘z qo‘shish", f"add:{arg}"), ("🔗 Ulashish", f"share:{arg}")],
                [("🗑 O‘chirish", f"del:{arg}")]))
        elif act == "add":
            state[uid] = {"step": "cards", "set": int(arg)}
            await m.answer("So‘zlarni yuboring, har qatorda bittadan:\n학교 - maktab\n친구 - do‘st")
        elif act == "del":
            run("DELETE FROM sets WHERE id=?", arg)
            run("DELETE FROM cards WHERE set_id=?", arg)
            await show_sets(m, uid)
        elif act == "share":
            me = await c.bot.me()
            await m.answer(f"https://t.me/{me.username}?start=set_{arg}")
        elif not cards:
            await m.answer("Set bo‘sh. Avval so‘z qo‘shing.")
        elif act == "quiz" and len({b for _, b in cards}) < 4:
            await m.answer("Test uchun kamida 4 xil ma’noli karta kerak.")
        else:
            s = state[uid] = {"step": act, "queue": random.sample(cards, len(cards)),
                              "all": cards, "score": 0, "n": 0}
            await (show_card if act == "learn" else ask_quiz)(m, s)
    elif s.get("step") == "learn" and s["queue"]:
        if act == "flip":
            await m.answer(f"{s['queue'][0][0]} = {s['queue'][0][1]}", reply_markup=kb(
                [("❌ Bilmadim", "no"), ("✅ Bildim", "yes")]))
        elif act in ("yes", "no"):
            card = s["queue"].pop(0)
            if act == "no":
                s["queue"].append(card)
            await show_card(m, s)
    elif s.get("step") == "quiz" and act == "q" and s["queue"]:
        n, i = map(int, arg.split(":"))
        if n != s["n"]:
            return  # eski tugma
        back = s["queue"].pop(0)[1]
        ok = s["opts"][i] == back
        s["score"] += ok
        await m.answer("✅ To‘g‘ri" if ok else f"❌ Javob: {back}")
        await ask_quiz(m, s)


@dp.message()
async def incoming(m: Message):
    uid = m.from_user.id
    s = state.get(uid)
    if not s:
        return await m.answer("Menyudan bo‘lim tanlang.", reply_markup=MENU)
    step, text = s["step"], (m.text or "").strip()

    if step == "item" and uid == ADMIN:
        f = get_file(m)
        if not f:
            return await m.answer("Fayl yuboring.")
        run("INSERT INTO items(kind,title,ftype,fid) VALUES(?,?,?,?)",
            s["kind"], (m.caption or "Nomsiz")[:60], *f)
        del state[uid]
        await m.answer("Saqlandi ✅")
    elif step == "ttitle" and uid == ADMIN:
        title, _, minutes = text.partition("|")
        if not title.strip() or not minutes.strip().isdigit():
            return await m.answer("Shunday yozing: 102-test Reading | 70")
        s.update(step="tkey", title=title.strip()[:60], minutes=int(minutes))
        await m.answer("Javoblar kalitini yuboring (1–4 raqamlari), masalan: 31422…")
    elif step == "tkey" and uid == ADMIN:
        key = "".join(text.split())
        if not key or set(key) - set("1234"):
            return await m.answer("Faqat 1, 2, 3, 4 raqamlari bo‘lsin.")
        s.update(step="tfiles", answers=key, files=[])
        await m.answer(f"{len(key)} ta javob. Endi PDF va audio fayllarni yuboring, tugagach /done.")
    elif step == "tfiles" and uid == ADMIN:
        f = get_file(m)
        if f:
            s["files"].append(f)
            await m.answer("Qabul qilindi. Yana yuboring yoki /done.")
    elif step == "solve":
        mine, key = "".join(text.split()), s["answers"]
        if len(mine) != len(key) or not mine.isdigit():
            return await m.answer(f"{len(key)} ta raqam yuboring (hozir {len(mine)} ta belgi).")
        wrong = [str(n) for n, (a, b) in enumerate(zip(mine, key), 1) if a != b]
        spent = int((time.time() - s["start"]) / 60)
        del state[uid]
        await m.answer(f"Natija: {len(key) - len(wrong)} / {len(key)}\n"
                       f"Vaqt: {spent} daqiqa" + (" (limitdan oshdi)" if spent > s["minutes"] else "")
                       + (f"\nXato savollar: {', '.join(wrong)}" if wrong else "\nHammasi to‘g‘ri! 🎉"))
    elif step == "stitle" and text:
        sid = run("INSERT INTO sets(uid,title) VALUES(?,?)", uid, text[:50]).lastrowid
        state[uid] = {"step": "cards", "set": sid}
        await m.answer("So‘zlarni yuboring, har qatorda bittadan:\n학교 - maktab\n친구 - do‘st")
    elif step == "cards":
        pairs = [[p.strip() for p in line.split("-", 1)] for line in text.splitlines() if "-" in line]
        pairs = [p for p in pairs if all(p)]
        for front, back in pairs:
            run("INSERT INTO cards(set_id,front,back) VALUES(?,?,?)", s["set"], front, back)
        await m.answer(f"{len(pairs)} ta karta qo‘shildi. Yana yuborishingiz mumkin.",
                       reply_markup=kb([("Setni ochish", f"s:{s['set']}")]))


async def main():
    await dp.start_polling(Bot(TOKEN))


if __name__ == "__main__":
    asyncio.run(main())
