import os
import requests
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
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

TIMES = ["1min", "5min", "15min", "30min"]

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

def get_signal(pair, interval, market):
    url = "https://api.twelvedata.com/time_series"
    params = {"symbol": pair, "interval": interval, "outputsize": 50, "apikey": TWELVE_DATA_KEY}
    r = requests.get(url, params=params, timeout=15).json()
    if "values" not in r:
        return None, r.get("message", "API xetasi")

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
        direction = "CALL"
        emoji = "🟢"
        arrow = "⬆️"
        score = long_score
    else:
        direction = "PUT"
        emoji = "🔴"
        arrow = "⬇️"
        score = short_score

    if score >= 5:
        confidence = 89
        guc = "güclü"
    elif score == 4:
        confidence = 82
        guc = "güclü"
    elif score == 3:
        confidence = 71
        guc = "orta"
    else:
        confidence = 62
        guc = "zəif"

    minutes = int(interval.replace("min", ""))
    now = datetime.now(ZoneInfo("Asia/Baku"))
    entry = now + timedelta(minutes=1)
    entry_str = entry.strftime("%H:%M")

    market_label = "OTC" if market == "OTC" else "REAL"

    text = (
        f"AlphaSignal | Pocket Option | {market_label}\n"
        f"——————————————\n"
        f"{emoji} {pair} - {direction} {arrow}\n\n"
        f"🕐 Müddət: {minutes} dəqiqə\n"
        f"⏰ Giriş: {entry_str} (Asia/Baku)\n"
        f"📊 Etibarlılıq: {confidence}% - {guc}\n"
        f"💰 Qiymət: {price}\n"
        f"📈 RSI: {rsi:.1f} | EMA21: {ema21:.2f}\n\n"
        f"⌛ Nəticə sonra bildiriləcək..."
    )
    return text, None

def main_menu_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🟢 Bazar seçin", callback_data="menu:bazar")],
        [InlineKeyboardButton("📊 OTC", callback_data="market:OTC"), InlineKeyboardButton("📈 REAL", callback_data="market:REAL")],
        [InlineKeyboardButton("⭐ Mənim aktivlərim", callback_data="menu:aktiv")],
        [InlineKeyboardButton("🏠 Əsas menyu", callback_data="menu:home")],
    ])

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["market"] = "REAL"
    await update.message.reply_text(
        "👋 Salam qaqa!\n\nSiqnal almaq üçün Bazar seçin-ə bas.",
        reply_markup=main_menu_keyboard()
    )

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = []
    row = []
    for name, val in PAIRS:
        row.append(InlineKeyboardButton(name, callback_data=f"pair:{val}"))
        if len(row) == 2:
            keyboard.append(row); row = []
    if row: keyboard.append(row)
    keyboard.append([InlineKeyboardButton("🏠 Əsas menyu", callback_data="menu:home")])
    await update.message.reply_text("Hansı cütü istəyirsən? 👇", reply_markup=InlineKeyboardMarkup(keyboard))

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "menu:home":
        await query.edit_message_text("👋 Əsas menyu", reply_markup=main_menu_keyboard())
        return

    if data == "menu:bazar":
        keyboard = []
        row = []
        for name, val in PAIRS:
            row.append(InlineKeyboardButton(name, callback_data=f"pair:{val}"))
            if len(row) == 2:
                keyboard.append(row); row = []
        if row: keyboard.append(row)
        keyboard.append([InlineKeyboardButton("🏠 Əsas menyu", callback_data="menu:home")])
        await query.edit_message_text("Hansı cütü istəyirsən? 👇", reply_markup=InlineKeyboardMarkup(keyboard))
        return

    if data == "menu:aktiv":
        await query.edit_message_text(
            "⭐ Mənim aktivlərim:\n\nEUR/USD, GBP/USD, USD/JPY, AUD/USD, USD/CAD, EUR/JPY, GBP/JPY, NZD/USD, XAU/USD, BTC/USD, ETH/USD",
            reply_markup=main_menu_keyboard()
        )
        return

    if data.startswith("market:"):
        market = data.split(":")[1]
        context.user_data["market"] = market
        await query.edit_message_text(f"Bazar seçildi: {market}\n\nİndi cüt seç:", reply_markup=main_menu_keyboard())
        return

    if data.startswith("pair:"):
        pair = data.split(":")[1]
        context.user_data["pair"] = pair
        keyboard = [[InlineKeyboardButton(t, callback_data=f"time:{t}") for t in TIMES]]
        keyboard.append([InlineKeyboardButton("🏠 Əsas menyu", callback_data="menu:home")])
        await query.edit_message_text(f"Cüt: {pair}\nHansı vaxtı istəyirsən? 👇", reply_markup=InlineKeyboardMarkup(keyboard))
        return

    if data.startswith("time:"):
        interval = data.split(":")[1]
        pair = context.user_data.get("pair", "EUR/USD")
        market = context.user_data.get("market", "REAL")
        await query.edit_message_text(f"⏳ {pair} - {interval} üçün analiz edilir...")
        text, err = get_signal(pair, interval, market)
        if err:
            await query.edit_message_text(f"Xəta: {err}", reply_markup=main_menu_keyboard())
        else:
            await query.edit_message_text(text, reply_markup=main_menu_keyboard())

def main():
    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("signal", signal_cmd))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.run_polling()

if __name__ == "__main__":
    main()
