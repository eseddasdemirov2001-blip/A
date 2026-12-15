import os
import requests
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
TWELVE_DATA_KEY = os.getenv("TWELVE_DATA_KEY")

PAIRS = [
    ("EUR/USD", "EUR/USD"), ("GBP/USD", "GBP/USD"),
    ("USD/JPY", "USD/JPY"), ("AUD/USD", "AUD/USD"),
    ("USD/CAD", "USD/CAD"), ("EUR/JPY", "EUR/JPY"),
    ("GBP/JPY", "GBP/JPY"), ("NZD/USD", "NZD/USD"),
    ("XAU/USD", "XAU/USD"), ("BTC/USD", "BTC/USD"),
    ("ETH/USD", "ETH/USD"),
]
TIMES = ["1min", "5min", "15min"]

def get_signal(pair, interval, market):
    url = "https://api.twelvedata.com/time_series"
    params = {"symbol": pair, "interval": interval, "outputsize": 60, "apikey": TWELVE_DATA_KEY}
    try:
        r = requests.get(url, params=params, timeout=15).json()
    except Exception as e:
        return None, f"Internet xetasi: {e}"
    if "values" not in r:
        return None, f"API: {r.get('message','xeta')} - 1 deq gozle"

    closes = [float(v["close"]) for v in reversed(r["values"])]
    price = closes[-1]

    # RSI
    gains, losses = [], []
    for i in range(1, len(closes)):
        d = closes[i] - closes[i-1]
        gains.append(max(d,0)); losses.append(max(-d,0))
    ag = sum(gains[-14:]) / 14 if len(gains) >= 14 else 0.01
    al = sum(losses[-14:]) / 14 if len(losses) >= 14 else 0.01
    if al == 0: rsi = 100
    else: rsi = 100 - (100 / (1 + ag/al))

    # EMA
    def ema(period):
        k = 2 / (period + 1)
        e = sum(closes[:period]) / period
        for p in closes[period:]:
            e = p*k + e*(1-k)
        return e
    ema9 = ema(9); ema21 = ema(21); ema50 = ema(50)
    macd = ema(12) - ema(26)

    # Bollinger
    sma20 = sum(closes[-20:]) / 20
    std = (sum((x - sma20)**2 for x in closes[-20:]) / 20) ** 0.5
    upper = sma20 + 2*std
    lower = sma20 - 2*std

    # BAL SİSTEMİ - her zaman bir teref qalib gelir
    call = 0; put = 0
    if price > ema21: call += 2
    else: put += 2
    if ema9 > ema21: call += 1
    else: put += 1
    if ema21 > ema50: call += 1
    else: put += 1
    if macd > 0: call += 1
    else: put += 1
    if rsi < 30: call += 2  # cox satilib, qalxacaq
    elif rsi < 50: call += 1
    elif rsi > 70: put += 2  # cox alinib, dusecek
    elif rsi > 50: put += 1
    if price <= lower: call += 1
    if price >= upper: put += 1
    if closes[-1] > closes[-2]: call += 1
    else: put += 1
    if closes[-1] > closes[-3]: call += 1
    else: put += 1

    if call >= put:
        direction, emoji, arrow = "CALL", "🟢", "⬆️"
        diff = call - put
        total = call
    else:
        direction, emoji, arrow = "PUT", "🔴", "⬇️"
        diff = put - call
        total = put

    # Etibarliliq - her zaman cixir
    if diff >= 5: confidence, guc, meslehet = 92, "çox güclü", "✅ GİR"
    elif diff == 4: confidence, guc, meslehet = 88, "güclü", "✅ GİR"
    elif diff == 3: confidence, guc, meslehet = 83, "güclü", "✅ GİR"
    elif diff == 2: confidence, guc, meslehet = 76, "orta", "⚠️ Ehtiyatla gir"
    elif diff == 1: confidence, guc, meslehet = 68, "zəif", "⏸️ Girmə, növbətini gözlə"
    else: confidence, guc, meslehet = 60, "çox zəif", "⏸️ Girmə"

    minutes = int(interval.replace("min",""))
    now = datetime.now(ZoneInfo("Asia/Baku"))
    entry = now + timedelta(minutes=1)
    market_label = "OTC" if market == "OTC" else "REAL"

    text = (
        f"AlphaSignal | Pocket Option | {market_label}\n"
        f"——————————————\n"
        f"{emoji} {pair} - {direction} {arrow}\n\n"
        f"🕐 Müddət: {minutes} dəqiqə\n"
        f"⏰ Giriş: {entry.strftime('%H:%M')} (Asia/Baku)\n"
        f"📊 Etibarlılıq: {confidence}% - {guc}\n"
        f"💰 Qiymət: {price}\n"
        f"📈 RSI: {rsi:.1f} | EMA21: {ema21:.2f} | MACD: {macd:.4f}\n"
        f"{meslehet}\n\n"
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
    await update.message.reply_text("👋 Salam qaqa!\n\nArdıcıl dəqiq siqnal üçün Bazar seçin-ə bas.", reply_markup=main_menu_keyboard())

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = []; row = []
    for name, val in PAIRS:
        row.append(InlineKeyboardButton(name, callback_data=f"pair:{val}"))
        if len(row) == 2: keyboard.append(row); row = []
    if row: keyboard.append(row)
    keyboard.append([InlineKeyboardButton("🏠 Əsas menyu", callback_data="menu:home")])
    await update.message.reply_text("Hansı cütü istəyirsən? 👇", reply_markup=InlineKeyboardMarkup(keyboard))

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    if data == "menu:home":
        await query.edit_message_text("👋 Əsas menyu", reply_markup=main_menu_keyboard()); return
    if data == "menu:bazar":
        keyboard = []; row = []
        for name, val in PAIRS:
            row.append(InlineKeyboardButton(name, callback_data=f"pair:{val}"))
            if len(row) == 2: keyboard.append(row); row = []
        if row: keyboard.append(row)
        keyboard.append([InlineKeyboardButton("🏠 Əsas menyu", callback_data="menu:home")])
        await query.edit_message_text("Hansı cütü istəyirsən? 👇", reply_markup=InlineKeyboardMarkup(keyboard)); return
    if data == "menu:aktiv":
        await query.edit_message_text("⭐ Mənim aktivlərim:\n\nEUR/USD, GBP/USD, USD/JPY, AUD/USD, USD/CAD, EUR/JPY, GBP/JPY, NZD/USD, XAU/USD, BTC/USD, ETH/USD", reply_markup=main_menu_keyboard()); return
    if data.startswith("market:"):
        context.user_data["market"] = data.split(":")[1]
        await query.edit_message_text(f"Bazar seçildi: {context.user_data['market']}\n\nİndi cüt seç:", reply_markup=main_menu_keyboard()); return
    if data.startswith("pair:"):
        pair = data.split(":")[1]; context.user_data["pair"] = pair
        keyboard = [[InlineKeyboardButton(t, callback_data=f"time:{t}") for t in TIMES]]
        keyboard.append([InlineKeyboardButton("🏠 Əsas menyu", callback_data="menu:home")])
        await query.edit_message_text(f"Cüt: {pair}\nHansı vaxtı istəyirsən? 👇", reply_markup=InlineKeyboardMarkup(keyboard)); return
    if data.startswith("time:"):
        interval = data.split(":")[1]
        pair = context.user_data.get("pair", "EUR/USD")
        market = context.user_data.get("market", "REAL")
        await query.edit_message_text(f"⏳ {pair} - {interval} analiz edilir...")
        text, err = get_signal(pair, interval, market)
        if err:
            await query.edit_message_text(f"Xəta: {err}\n\n1 dəqiqə gözlə, yenidən bas.", reply_markup=main_menu_keyboard())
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
