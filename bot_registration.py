# ربات ثبت‌نام کنکورستان: فیش + نام + پایه/رشته + شماره
# pip install python-telegram-bot pytesseract Pillow
# sudo apt install tesseract-ocr tesseract-ocr-fas   (برای OCR فارسی)
# TELEGRAM_TOKEN=... ADMIN_ID=... python bot_registration.py

import os, re, json, csv, io
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardRemove
from telegram.ext import (Application, CommandHandler, MessageHandler,
                          ConversationHandler, CallbackQueryHandler,
                          ContextTypes, filters)

try:
    import pytesseract
    from PIL import Image
    HAS_OCR = True
except Exception:
    HAS_OCR = False

TOKEN = os.environ["TELEGRAM_TOKEN"]
ADMIN_ID = int(os.environ["ADMIN_ID"])
OUT_CSV = "students.csv"
OUT_JSON = "students.json"

RECEIPT, NAME, GRADE, PHONE, CONFIRM = range(5)
GRADES = ["دهم", "یازدهم", "دوازدهم"]

def extract_info(text: str) -> dict:
    """استخراج تاریخ، ساعت و ۴ رقم آخر کارت از متن OCR فیش"""
    info = {"date": "", "time": "", "card_last4": ""}
    # تاریخ شمسی/میلادی: 1404/08/15 یا 1404-08-15 یا 15/08/1404
    m = re.search(r"(1[34]\d{2})[/\-](0?[1-9]|1[0-2])[/\-](0?[1-9]|[12]\d|3[01])", text)
    if m: info["date"] = m.group(0)
    # ساعت: 14:30 یا 14:30:05
    m = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)(?::[0-5]\d)?\b", text)
    if m: info["time"] = m.group(0)
    # شماره کارت: 16 رقم با فاصله/خط تیره — ۴ رقم آخر
    m = re.search(r"(\d{4})[\s\-]?(\d{4})[\s\-]?(\d{4})[\s\-]?(\d{4})", text.replace(" ", " "))
    if m: info["card_last4"] = m.group(4)
    else:
        # اگر فقط ۴ رقم آخر کارت مبدا نوشته شده باشد
        m = re.search(r"(?:کارت|مبدا|مبدأ)[^\d]{0,20}(\d{4})\b", text)
        if m: info["card_last4"] = m.group(1)
    return info

def save(record: dict):
    # JSON
    data = []
    if os.path.exists(OUT_JSON):
        data = json.load(open(OUT_JSON, encoding="utf-8"))
    data.append(record)
    json.dump(data, open(OUT_JSON, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    # CSV (خروجی اکسل‌خوان)
    fields = ["telegram_id", "username", "name", "grade", "major", "phone",
              "date", "time", "card_last4", "amount", "registered_at"]
    new = not os.path.exists(OUT_CSV)
    with open(OUT_CSV, "a", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        if new: w.writeheader()
        w.writerow({k: record.get(k, "") for k in fields})

async def start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    kb = [[InlineKeyboardButton("📝 شروع ثبت‌نام", callback_data="begin")]]
    await update.message.reply_text(
        "سلام 👋 به ربات ثبت‌نام کنکورستان خوش آمدید.\n"
        "برای ثبت‌نام روی دکمه زیر بزنید:",
        reply_markup=InlineKeyboardMarkup(kb))
    return ConversationHandler.END

async def begin(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    await q.edit_message_text("📸 لطفاً عکس فیش واریزی رو بفرستید:")
    return RECEIPT

async def got_receipt(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    photo = update.message.photo[-1]  # بزرگ‌ترین سایز
    ctx.user_data["file_id"] = photo.file_id
    info = {"date": "", "time": "", "card_last4": "", "amount": ""}
    if HAS_OCR:
        try:
            f = await ctx.bot.get_file(photo.file_id)
            buf = io.BytesIO(await f.download_as_bytearray())
            text = pytesseract.image_to_string(Image.open(buf), lang="fas+eng")
            info = extract_info(text)
            amt = re.search(r"([\d,]{4,})\s*(?:ریال|تومان)", text)
            if amt: info["amount"] = amt.group(1)
        except Exception:
            pass
    ctx.user_data["receipt_info"] = info
    found = "، ".join(f"{k}: {v}" for k, v in
                      [("تاریخ", info["date"]), ("ساعت", info["time"]),
                       ("۴ رقم آخر کارت", info["card_last4"]), ("مبلغ", info["amount"])] if v)
    msg = "✅ فیش دریافت شد." + (f"\nاز روی فیش خوانده شد: {found}" if found else
          "\n(خواندن خودکار از فیش ممکن نشد؛ در بررسی نهایی تأیید می‌شود.)")
    await update.message.reply_text(msg + "\n\nحالا نام و نام خانوادگی:")
    return NAME

async def got_name(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    ctx.user_data["name"] = update.message.text.strip()
    kb = [[InlineKeyboardButton(g, callback_data=f"grade_{g}")] for g in GRADES]
    await update.message.reply_text("پایه تحصیلی:", reply_markup=InlineKeyboardMarkup(kb))
    return GRADE

async def got_grade(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    ctx.user_data["grade"] = q.data.replace("grade_", "")
    await q.edit_message_text(f"پایه: {ctx.user_data['grade']}\n\nرشته (تجربی، ریاضی، انسانی و...):")
    return PHONE  # رشته + شماره در پیام بعدی گرفته می‌شود

async def got_major_phone(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    ctx.user_data["major"] = update.message.text.strip()
    await update.message.reply_text("📱 حالا شماره تلفن (۱۱ رقم، شروع با 09):",
                                    reply_markup=ReplyKeyboardRemove())
    return CONFIRM

async def got_phone(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    phone = re.sub(r"\D", "", update.message.text)
    if not re.fullmatch(r"09\d{9}", phone):
        await update.message.reply_text("شماره معتبر نیست. مثال: 09121884892")
        return CONFIRM
    u = update.effective_user; d = ctx.user_data; info = d.get("receipt_info", {})
    record = {
        "telegram_id": u.id, "username": u.username or "", "name": d["name"],
        "grade": d["grade"], "major": d["major"], "phone": phone,
        "date": info.get("date", ""), "time": info.get("time", ""),
        "card_last4": info.get("card_last4", ""), "amount": info.get("amount", ""),
        "registered_at": datetime.now().isoformat(timespec="seconds"),
    }
    save(record)
    # ارسال به مدیر
    caption = (f"🆕 ثبت‌نام جدید\n\n👤 {record['name']}\n"
               f"🎓 پایه: {record['grade']} | رشته: {record['major']}\n"
               f"📱 {phone}\n🧾 تاریخ: {record['date']} ساعت: {record['time']}\n"
               f"💳 ۴ رقم آخر کارت: {record['card_last4']}\n💰 مبلغ: {record['amount']}")
    try:
        await ctx.bot.send_photo(ADMIN_ID, d["file_id"], caption=caption)
    except Exception:
        await ctx.bot.send_message(ADMIN_ID, caption)
    await update.message.reply_text(
        "✅ ثبت‌نام شما انجام شد!\nهمکاران کنکورستان به‌زودی برای تأیید با شما در ارتباط خواهند بود.\nموفق باشید 🌟")
    return ConversationHandler.END

async def cancel(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("ثبت‌نام لغو شد.", reply_markup=ReplyKeyboardRemove())
    return ConversationHandler.END

def main():
    app = Application.builder().token(TOKEN).build()
    conv = ConversationHandler(
        entry_points=[CallbackQueryHandler(begin, pattern="^begin$")],
        states={
            RECEIPT: [MessageHandler(filters.PHOTO, got_receipt)],
            NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, got_name)],
            GRADE: [CallbackQueryHandler(got_grade, pattern="^grade_")],
            PHONE: [MessageHandler(filters.TEXT & ~filters.COMMAND, got_major_phone)],
            CONFIRM: [MessageHandler(filters.TEXT & ~filters.COMMAND, got_phone)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )
    app.add_handler(CommandHandler("start", start))
    app.add_handler(conv)
    app.run_polling()

if __name__ == "__main__":
    main()
