import os
import requests
import asyncio
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
TWELVE_DATA_KEY = os.getenv("TWELVE_DATA_KEY")

PAIRS = [
    ("EUR/USD", "EUR/USD"),
    ("GBP/USD", "GBP/USD"),
    ("USD/JPY", "USD/JPY"),
    ("AUD/USD", "AUD/USD"),
    ("USD/CAD", "USD/CAD"),
    ("EUR/JPY", "EUR/JPY"),
    ("GBP/JPY", "GBP/JPY"),
    ("NZD/USD", "NZD/USD"),
    ("XAU/USD", "XAU/USD"),
    ("BTC/USD", "BTC/USD"),
    ("ETH/USD", "ETH/USD"),
]

TIMES = ["1m", "5m", "15m", "30m"]

def get_rsi(prices, period=14):
    gains, losses = [], []
    for i in range(1, len(prices)):
        diff = prices[i] - prices[i-1]
        if diff >= 0:
            gains.append(diff); losses.append(0)
        else:
            gains.append(0); losses.append(-diff)
    if len(gains) < period:
        return 50
    avg_gain = sum(gains[-period:]) / period
    avg_loss = sum(losses[-period:]) / period
    if avg_loss == 0:
        return 100
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))

def get_signal(pair, interval):
    symbol = pair.replace("/", "")
    url = f"https://api.twelvedata.com/time_series?symbol={symbol}&interval={interval}&outputsize=50&apikey={TWELVE_DATA_KEY}"
    r = requests.get(url, timeout=15).json()
    if "values" not in r:
        return None, r.get("message", "API xətası")
    
    values = list(reversed(r["values"]))
    closes = [float(v["close"]) for v in values]
    price = closes[-1]
    rsi = get_rsi(closes)
    ema21 = sum(closes[-21:]) / 21

    long_score, short_score = 0, 0
    if price > ema21: long_score += 1
    else: short_score += 1
    if rsi < 35: long_score += 1
    if rsi > 65: short_score += 1
    if closes[-1] > closes[-2]: long_score += 1
    else: short_score += 1
    if rsi > 50: long_score += 1
    else: short_score += 1
    if closes[-1] > closes[-3]: long_score += 1
    else: short_score += 1

    if long_score > short_score:
        direction = "YUXARI ⬆️ CALL"
        score = long_score
    else:
        direction = "AŞAĞI ⬇️ PUT"
        score = short_score

    if score >= 4: guc = "YÜKSƏK 🔥"
    elif score == 3: guc = "ORTA ⚠️"
    else: guc = "ZƏİF ❌"

    expiry = interval.replace("m", " dəqiqə")
    text = (
        f"📊 *Pocket Option Siqnalı*\n\n"
        f"PAIR: {pair}\n"
        f"TIME: {interval}\n"
        f"PRICE: {price}\n"
        f"RSI: {rsi:.2f}\n"
        f"EMA21: {ema21:.2f}\n\n"
        f"YÖN: *{direction}*\n"
        f"GİRİŞ: Növbəti şam\n"
        f"EXPIRY: {expiry}\n"
        f"GÜC: {guc}\n"
        f"SCORE: {score}/5\n\n"
        f"⚠️ OTC-də oynama, ancaq real cütlükdə!"
    )
    return text, None

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Salam qaqa! 👋 Siqnal üçün /signal yaz.")

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = []
    row = []
    for name, val in PAIRS:
        row.append(InlineKeyboardButton(name, callback_data=f"pair:{val}"))
        if len(row) == 2:
            keyboard.append(row); row = []
    if row: keyboard.append(row)
    await update.message.reply_text("Hansı cütü istəyirsən? 👇", reply_markup=InlineKeyboardMarkup(keyboard))

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

    if data.startswith("pair:"):
        pair = data.split(":")[1]
        context.user_data["pair"] = pair
        keyboard = [[InlineKeyboardButton(t, callback_data=f"time:{t}") for t in TIMES]]
        await query.edit_message_text(f"Cüt: {pair}\nHansı vaxtı istəyirsən? 👇", reply_markup=InlineKeyboardMarkup(keyboard))

    elif data.startswith("time:"):
        interval = data.split(":")[1]
        pair = context.user_data.get("pair", "EUR/USD")
        await query.edit_message_text(f"⏳ {pair} - {interval} üçün analiz edilir...")
        text, err = get_signal(pair, interval)
        if err:
            await query.edit_message_text(f"Xəta: {err}")
        else:
            await query.edit_message_text(text, parse_mode="Markdown")

def main():
    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("signal", signal_cmd))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.run_polling()

if __name__ == "__main__":
    main()
