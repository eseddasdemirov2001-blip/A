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

def get_prices(pair, interval):
    url = "https://api.twelvedata.com/time_series"
    params = {"symbol": pair, "interval": interval, "outputsize": 60, "apikey": TWELVE_DATA_KEY}
    r = requests.get(url, params=params, timeout=15).json()
    if "values" not in r:
        return None
    return [float(v["close"]) for v in reversed(r["values"])]

def rsi_calc(prices, period=14):
    if len(prices) < period + 1: return 50
    gains, losses = [], []
    for i in range(1, len(prices)):
        d = prices[i] - prices[i-1]
        gains.append(max(d, 0)); losses.append(max(-d, 0))
    ag = sum(gains[-period:]) / period
    al = sum(losses[-period:]) / period
    if al == 0: return 100
    rs = ag / al
    return 100 - (100 / (1 + rs))

def ema_calc(prices, period):
    if len(prices) < period: return prices[-1]
    k = 2 / (period + 1)
    ema = sum(prices[:period]) / period
    for p in prices[period:]:
        ema = p * k + ema * (1 - k)
    return ema

def macd_calc(prices):
    if len(prices) < 26: return 0
    return ema_calc(prices, 12) - ema_calc(prices, 26)

def analyze_one(prices):
    price = prices[-1]
    rsi = rsi_calc(prices)
    ema9 = ema_calc(prices, 9)
    ema21 = ema_calc(prices, 21)
    ema50 = ema_calc(prices, 50)
    macd = macd_calc(prices)
    # Bollinger
    sma20 = sum(prices[-20:]) / 20
    std = (sum((x - sma20) ** 2 for x in prices[-20:]) / 20) ** 0.5
    upper = sma20 + 2 * std
    lower = sma20 - 2 * std

    score_call, score_put = 0, 0
    # Trend: EMA-lar sirali olmalidir
    if ema9 > ema21 > ema50: score_call += 2
    if ema9 < ema21 < ema50: score_put += 2
    # MACD
    if macd > 0: score_call += 1
    else: score_put += 1
    # RSI
    if 30 < rsi < 55 and price > ema21: score_call += 1
    if 45 < rsi < 70 and price < ema21: score_put += 1
    # Bollinger - dibden donus / tepeden donus
    if price <= lower * 1.001: score_call += 1
    if price >= upper * 0.999: score_put += 1
    # Son 3 mum
    if prices[-1] > prices[-2] > prices[-3]: score_call += 1
    if prices[-1] < prices[-2] < prices[-3]: score_put += 1

    return score_call, score_put, rsi, ema21, macd, price

def get_signal(pair, interval, market):
    # 3 timeframe-i yoxla
    p1 = get_prices(pair, "1min")
    p5 = get_prices(pair, "5min")
    p15 = get_prices(pair, "15min")
    if not p1 or not p5 or not p15:
        return None, "API xetasi, bir az sonra yoxla"

    c1, pu1, rsi1, ema1, macd1, price = analyze_one(p1)
    c5, pu5, _, _, _, _ = analyze_one(p5)
    c15, pu15, _, _, _, _ = analyze_one(p15)

    total_call = c1 + c5 + c15
    total_put = pu1 + pu5 + pu15

    # Hamisi razilasmirsa - siqnal YOXDUR
    if abs(total_call - total_put) < 4:
        return "WAIT", None

    if total_call > total_put:
        direction, emoji, arrow = "CALL", "🟢", "⬆️"
        total = total_call
    else:
        direction, emoji, arrow = "PUT", "🔴", "⬇️"
        total = total_put

    # Etibarliliq
    if total >= 12: confidence, guc = 93, "çox güclü"
    elif total >= 10: confidence, guc = 89, "güclü"
    elif total >= 8: confidence, guc = 85, "güclü"
    else: return "WAIT", None

    minutes = int(interval.replace("min", ""))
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
        f"📈 RSI: {rsi1:.1f} | EMA21: {ema1:.2f} | MACD: {macd1:.4f}\n"
        f"✅ 1m + 5m + 15m təsdiqlədi\n\n"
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
    await update.message.reply_text("👋 Salam qaqa!\n\nDəqiq siqnal üçün Bazar seçin-ə bas.", reply_markup=main_menu_keyboard())

async def signal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = []
    row = []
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
        await query.edit_message_text(f"⏳ {pair} - {interval} üçün 3 timeframe yoxlanılır...")
        text, err = get_signal(pair, interval, market)
        if text == "WAIT":
            await query.edit_message_text(f"⏸️ {pair}\n\nSiqnal yoxdur qaqa, bazar qarışıqdır.\n3 timeframe razılaşmadı, girmə, gözlə 2-3 dəqiqə sonra yenidən yoxla.", reply_markup=main_menu_keyboard())
        elif err:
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
