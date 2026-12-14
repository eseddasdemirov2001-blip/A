import os
import requests
import pandas as pd
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

# ============================================================
# TELEGRAM və TWELVE DATA AÇARLARI
# GitHub-a yükləyəndə bunları KODUN İÇİNƏ YAZMA.
# Hostingdə environment variables kimi əlavə et:
# TELEGRAM_TOKEN
# TWELVE_DATA_KEY
# ============================================================

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "")
TWELVE_DATA_KEY = os.getenv("TWELVE_DATA_KEY", "")

# Hər istifadəçi üçün seçilmiş aktiv/timeframe
user_settings = {}

# Dəstəklənən timeframe-lər
ALLOWED_TIMEFRAMES = {
    "1min": "1 dəqiqə",
    "5min": "5 dəqiqə",
    "15min": "15 dəqiqə",
    "30min": "30 dəqiqə",
    "1h": "1 saat",
}

# ============================================================
# TWELVE DATA-DAN ŞAM MƏLUMATI AL
# ============================================================

def get_data(symbol: str, interval: str):
    url = "https://api.twelvedata.com/time_series"

    params = {
        "symbol": symbol,
        "interval": interval,
        "outputsize": 100,
        "apikey": TWELVE_DATA_KEY,
    }

    try:
        response = requests.get(url, params=params, timeout=15)
        data = response.json()
    except Exception:
        return None, "Qiymət məlumatını almaq mümkün olmadı."

    if "values" not in data:
        message = data.get("message", "Aktiv tapılmadı və ya API limiti dolub.")
        return None, message

    df = pd.DataFrame(data["values"])

    if len(df) < 30:
        return None, "Analiz üçün kifayət qədər şam məlumatı yoxdur."

    df = df.iloc[::-1].reset_index(drop=True)

    for column in ["open", "high", "low", "close"]:
        df[column] = pd.to_numeric(df[column], errors="coerce")

    df = df.dropna(subset=["open", "high", "low", "close"])

    return df, None


# ============================================================
# İNDİKATORLAR
# ============================================================

def calculate_indicators(df):
    # EMA 9 / 21
    df["EMA9"] = df["close"].ewm(span=9, adjust=False).mean()
    df["EMA21"] = df["close"].ewm(span=21, adjust=False).mean()

    # RSI 14
    delta = df["close"].diff()

    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)

    avg_gain = gain.rolling(14).mean()
    avg_loss = loss.rolling(14).mean()

    rs = avg_gain / avg_loss.replace(0, pd.NA)
    df["RSI"] = 100 - (100 / (1 + rs))

    # MACD
    ema12 = df["close"].ewm(span=12, adjust=False).mean()
    ema26 = df["close"].ewm(span=26, adjust=False).mean()

    df["MACD"] = ema12 - ema26
    df["MACD_SIGNAL"] = df["MACD"].ewm(span=9, adjust=False).mean()

    return df


# ============================================================
# ANALİZ
# ============================================================

def analyze(symbol: str, interval: str):
    df, error = get_data(symbol, interval)

    if df is None:
        return None, error

    df = calculate_indicators(df)

    last = df.iloc[-1]

    long_score = 0
    short_score = 0

    reasons_long = []
    reasons_short = []

    # 1. EMA
    if last["EMA9"] > last["EMA21"]:
        long_score += 1
        reasons_long.append("EMA bullish")
    elif last["EMA9"] < last["EMA21"]:
        short_score += 1
        reasons_short.append("EMA bearish")

    # 2. RSI
    rsi = float(last["RSI"])

    if 50 < rsi < 70:
        long_score += 1
        reasons_long.append(f"RSI {rsi:.1f}")
    elif 30 < rsi < 50:
        short_score += 1
        reasons_short.append(f"RSI {rsi:.1f}")

    # 3. MACD
    if last["MACD"] > last["MACD_SIGNAL"]:
        long_score += 1
        reasons_long.append("MACD bullish")
    elif last["MACD"] < last["MACD_SIGNAL"]:
        short_score += 1
        reasons_short.append("MACD bearish")

    # 4. Trend / qiymətin EMA21-ə görə mövqeyi
    if last["close"] > last["EMA21"]:
        long_score += 1
        reasons_long.append("Price > EMA21")
    elif last["close"] < last["EMA21"]:
        short_score += 1
        reasons_short.append("Price < EMA21")

    # 5. Son bağlanan şamın istiqaməti
    if last["close"] > last["open"]:
        long_score += 1
        reasons_long.append("Bullish candle")
    elif last["close"] < last["open"]:
        short_score += 1
        reasons_short.append("Bearish candle")

    # Siqnal
    if long_score >= 4 and long_score > short_score:
        signal = "🟢 LONG"
        strength = "GÜCLÜ"
        reasons = reasons_long
    elif short_score >= 4 and short_score > long_score:
        signal = "🔴 SHORT"
        strength = "GÜCLÜ"
        reasons = reasons_short
    elif long_score == 3 and long_score > short_score:
        signal = "🟡 LONG"
        strength = "ORTA"
        reasons = reasons_long
    elif short_score == 3 and short_score > long_score:
        signal = "🟠 SHORT"
        strength = "ORTA"
        reasons = reasons_short
    else:
        signal = "⚪ WAIT / NO TRADE"
        strength = "ZƏİF / QARIŞIQ"
        reasons = []

    return {
        "signal": signal,
        "strength": strength,
        "long": long_score,
        "short": short_score,
        "price": float(last["close"]),
        "rsi": rsi,
        "reasons": reasons,
    }, None


# ============================================================
# /START
# ============================================================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "🤖 SIGNAL BOT aktivdir!\n\n"
        "Aktiv seç:\n"
        "/asset XAU/USD\n"
        "/asset BTC/USD\n"
        "/asset EUR/USD\n\n"
        "Timeframe seç:\n"
        "/tf 1min\n"
        "/tf 5min\n"
        "/tf 15min\n"
        "/tf 30min\n"
        "/tf 1h\n\n"
        "Analiz:\n"
        "/signal\n\n"
        "Hazırkı seçim:\n"
        "/status"
    )
    await update.message.reply_text(text)


# ============================================================
# /ASSET
# ============================================================

async def asset(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id

    if user_id not in user_settings:
        user_settings[user_id] = {
            "symbol": "XAU/USD",
            "interval": "1min",
        }

    if not context.args:
        await update.message.reply_text(
            "Aktiv yaz.\n\n"
            "Məsələn:\n"
            "/asset XAU/USD\n"
            "/asset BTC/USD\n"
            "/asset EUR/USD"
        )
        return

    symbol = " ".join(context.args).upper().strip()

    user_settings[user_id]["symbol"] = symbol

    await update.message.reply_text(
        f"✅ Aktiv seçildi:\n\n"
        f"📊 {symbol}\n\n"
        f"İndi /signal yaz."
    )


# ============================================================
# /TF
# ============================================================

async def timeframe(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id

    if user_id not in user_settings:
        user_settings[user_id] = {
            "symbol": "XAU/USD",
            "interval": "1min",
        }

    if not context.args:
        await update.message.reply_text(
            "Timeframe seç:\n\n"
            "/tf 1min\n"
            "/tf 5min\n"
            "/tf 15min\n"
            "/tf 30min\n"
            "/tf 1h"
        )
        return

    interval = context.args[0].lower().strip()

    if interval not in ALLOWED_TIMEFRAMES:
        await update.message.reply_text(
            "❌ Bu timeframe dəstəklənmir.\n\n"
            "İstifadə et:\n"
            "/tf 1min\n"
            "/tf 5min\n"
            "/tf 15min\n"
            "/tf 30min\n"
            "/tf 1h"
        )
        return

    user_settings[user_id]["interval"] = interval

    await update.message.reply_text(
        f"✅ Timeframe seçildi:\n\n"
        f"⏱ {ALLOWED_TIMEFRAMES[interval]}\n\n"
        f"İndi /signal yaz."
    )


# ============================================================
# /STATUS
# ============================================================

async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id

    settings = user_settings.get(
        user_id,
        {"symbol": "XAU/USD", "interval": "1min"}
    )

    await update.message.reply_text(
        f"⚙️ Hazırkı seçim:\n\n"
        f"📊 Aktiv: {settings['symbol']}\n"
        f"⏱ Timeframe: {settings['interval']}\n\n"
        f"Analiz üçün /signal yaz."
    )


# ============================================================
# /SIGNAL
# ============================================================

async def signal(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id

    settings = user_settings.get(
        user_id,
        {"symbol": "XAU/USD", "interval": "1min"}
    )

    symbol = settings["symbol"]
    interval = settings["interval"]

    await update.message.reply_text(
        f"🔎 Analiz edilir...\n\n"
        f"📊 {symbol}\n"
        f"⏱ {ALLOWED_TIMEFRAMES.get(interval, interval)}"
    )

    result, error = analyze(symbol, interval)

    if result is None:
        await update.message.reply_text(
            f"❌ Analiz alınmadı.\n\n"
            f"Səbəb: {error}\n\n"
            f"Aktiv adının Twelve Data-da dəstəkləndiyini yoxla."
        )
        return

    reasons_text = "\n".join(
        f"• {reason}" for reason in result["reasons"]
    )

    message = (
        f"📊 {symbol}\n"
        f"⏱ {ALLOWED_TIMEFRAMES.get(interval, interval)}\n\n"
        f"💰 Price: {result['price']}\n"
        f"RSI: {result['rsi']:.2f}\n\n"
        f"🟢 LONG score: {result['long']}/5\n"
        f"🔴 SHORT score: {result['short']}/5\n\n"
        f"📢 {result['signal']}\n"
        f"📌 Güc: {result['strength']}\n"
    )

    if reasons_text:
        message += f"\nTəsdiqlər:\n{reasons_text}\n"

    message += (
        "\n⚠️ Bu, texniki analiz siqnalıdır; "
        "nəticəyə və qazanca zəmanət vermir."
    )

    await update.message.reply_text(message)


# ============================================================
# BOT
# ============================================================

def main():
    if not TELEGRAM_TOKEN:
        raise RuntimeError(
            "TELEGRAM_TOKEN environment variable tapılmadı."
        )

    if not TWELVE_DATA_KEY:
        raise RuntimeError(
            "TWELVE_DATA_KEY environment variable tapılmadı."
        )

    app = Application.builder().token(TELEGRAM_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("asset", asset))
    app.add_handler(CommandHandler("tf", timeframe))
    app.add_handler(CommandHandler("status", status))
    app.add_handler(CommandHandler("signal", signal))

    print("SIGNAL BOT STARTED")

    app.run_polling()


if __name__ == "__main__":
    main()
