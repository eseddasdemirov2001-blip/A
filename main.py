import os
import io
import html
import requests
import pandas as pd
import numpy as np
from telegram import Update, InputFile
from telegram.ext import Application, CommandHandler, ContextTypes
# =========================================================
# AYARLAR
# =========================================================
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "")
TWELVE_DATA_KEY = os.getenv("TWELVE_DATA_KEY", "")
ALLOWED_TIMEFRAMES = {
    "1min": "1 dəqiqə",
    "5min": "5 dəqiqə",
    "15min": "15 dəqiqə",
    "30min": "30 dəqiqə",
    "1h": "1 saat",
}
# Daha yüksək timeframe təsdiqi
CONFIRM_TF = {
    "1min": "5min",
    "5min": "15min",
    "15min": "30min",
    "30min": "1h",
    "1h": "1h",
}
user_settings = {}
# =========================================================
# DATA
# =========================================================
def get_data(symbol, interval, outputsize=150):
    url = "https://api.twelvedata.com/time_series"
    params = {
        "symbol": symbol,
        "interval": interval,
        "outputsize": outputsize,
        "apikey": TWELVE_DATA_KEY,
    }
    try:
        response = requests.get(
            url,
            params=params,
            timeout=20
        )
        data = response.json()
    except Exception as e:
        return None, f"Məlumat alınmadı: {e}"
    if "values" not in data:
        return None, data.get(
            "message",
            "Aktiv tapılmadı və ya API limiti bitib."
        )
    df = pd.DataFrame(data["values"])
    if len(df) < 60:
        return None, "Analiz üçün kifayət qədər məlumat yoxdur."
    df = df.iloc[::-1].reset_index(drop=True)
    for col in ["open", "high", "low", "close"]:
        df[col] = pd.to_numeric(
            df[col],
            errors="coerce"
        )
    df = df.dropna(
        subset=["open", "high", "low", "close"]
    )
    return df, None
# =========================================================
# INDICATORS
# =========================================================
def indicators(df):
    # EMA
    df["EMA9"] = df["close"].ewm(
        span=9,
        adjust=False
    ).mean()
    df["EMA21"] = df["close"].ewm(
        span=21,
        adjust=False
    ).mean()
    df["EMA50"] = df["close"].ewm(
        span=50,
        adjust=False
    ).mean()
    # RSI 14
    delta = df["close"].diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(
        alpha=1 / 14,
        adjust=False
    ).mean()
    avg_loss = loss.ewm(
        alpha=1 / 14,
        adjust=False
    ).mean()
    rs = avg_gain / avg_loss.replace(
        0,
        np.nan
    )
    df["RSI"] = 100 - (
        100 / (1 + rs)
    )
    # MACD
    ema12 = df["close"].ewm(
        span=12,
        adjust=False
    ).mean()
    ema26 = df["close"].ewm(
        span=26,
        adjust=False
    ).mean()
    df["MACD"] = ema12 - ema26
    df["MACD_SIGNAL"] = df["MACD"].ewm(
        span=9,
        adjust=False
    ).mean()
    df["MACD_HIST"] = (
        df["MACD"] -
        df["MACD_SIGNAL"]
    )
    # ATR
    tr1 = df["high"] - df["low"]
    tr2 = (
        df["high"] -
        df["close"].shift()
    ).abs()
    tr3 = (
        df["low"] -
        df["close"].shift()
    ).abs()
    tr = pd.concat(
        [tr1, tr2, tr3],
        axis=1
    ).max(axis=1)
    df["ATR"] = tr.rolling(14).mean()
    # Support / Resistance
    df["SUPPORT"] = df["low"].rolling(
        20
    ).min()
    df["RESISTANCE"] = df["high"].rolling(
        20
    ).max()
    return df
# =========================================================
# YUXARI TIMEFRAME TƏSDİQİ
# =========================================================
def higher_confirmation(symbol, interval):
    df, error = get_data(
        symbol,
        interval,
        100
    )
    if df is None:
        return "NEUTRAL"
    df = indicators(df)
    last = df.iloc[-1]
    bullish = 0
    bearish = 0
    if last["EMA9"] > last["EMA21"]:
        bullish += 1
    if last["EMA21"] > last["EMA50"]:
        bullish += 1
    if last["close"] > last["EMA21"]:
        bullish += 1
    if last["MACD"] > last["MACD_SIGNAL"]:
        bullish += 1
    if last["EMA9"] < last["EMA21"]:
        bearish += 1
    if last["EMA21"] < last["EMA50"]:
        bearish += 1
    if last["close"] < last["EMA21"]:
        bearish += 1
    if last["MACD"] < last["MACD_SIGNAL"]:
        bearish += 1
    if bullish >= 3 and bullish > bearish:
        return "BULLISH"
    if bearish >= 3 and bearish > bullish:
        return "BEARISH"
    return "NEUTRAL"
# =========================================================
# ANALİZ
# =========================================================
def analyze(symbol, interval):
    df, error = get_data(
        symbol,
        interval
    )
    if df is None:
        return None, error
    df = indicators(df)
    last = df.iloc[-1]
    prev = df.iloc[-2]
    long_score = 0
    short_score = 0
    long_reasons = []
    short_reasons = []
    # -----------------------------------------------------
    # EMA 9 / 21
    # -----------------------------------------------------
    if last["EMA9"] > last["EMA21"]:
        long_score += 15
        long_reasons.append(
            "EMA9 > EMA21"
        )
    elif last["EMA9"] < last["EMA21"]:
        short_score += 15
        short_reasons.append(
            "EMA9 < EMA21"
        )
    # -----------------------------------------------------
    # EMA 21 / 50
    # -----------------------------------------------------
    if last["EMA21"] > last["EMA50"]:
        long_score += 15
        long_reasons.append(
            "EMA21 > EMA50"
        )
    elif last["EMA21"] < last["EMA50"]:
        short_score += 15
        short_reasons.append(
            "EMA21 < EMA50"
        )
    # -----------------------------------------------------
    # PRICE / EMA21
    # -----------------------------------------------------
    if last["close"] > last["EMA21"]:
        long_score += 10
        long_reasons.append(
            "Qiymət EMA21 üstündə"
        )
    elif last["close"] < last["EMA21"]:
        short_score += 10
        short_reasons.append(
            "Qiymət EMA21 altında"
        )
    # -----------------------------------------------------
    # RSI
    # -----------------------------------------------------
    rsi = float(last["RSI"])
    if 52 <= rsi <= 68:
        long_score += 15
        long_reasons.append(
            f"RSI bullish: {rsi:.1f}"
        )
    elif 32 <= rsi <= 48:
        short_score += 15
        short_reasons.append(
            f"RSI bearish: {rsi:.1f}"
        )
    # -----------------------------------------------------
    # MACD
    # -----------------------------------------------------
    if (
        last["MACD"] >
        last["MACD_SIGNAL"]
        and
        last["MACD_HIST"] >
        prev["MACD_HIST"]
    ):
        long_score += 15
        long_reasons.append(
            "MACD bullish momentum"
        )
    elif (
        last["MACD"] <
        last["MACD_SIGNAL"]
        and
        last["MACD_HIST"] <
        prev["MACD_HIST"]
    ):
        short_score += 15
        short_reasons.append(
            "MACD bearish momentum"
        )
    # -----------------------------------------------------
    # SON ŞAM
    # -----------------------------------------------------
    if last["close"] > last["open"]:
        long_score += 5
        long_reasons.append(
            "Son şam bullish"
        )
    elif last["close"] < last["open"]:
        short_score += 5
        short_reasons.append(
            "Son şam bearish"
        )
    # -----------------------------------------------------
    # SUPPORT / RESISTANCE
    # -----------------------------------------------------
    support = float(last["SUPPORT"])
    resistance = float(last["RESISTANCE"])
    price = float(last["close"])
    distance_support = abs(
        price - support
    )
    distance_resistance = abs(
        resistance - price
    )
    atr = float(last["ATR"])
    if atr > 0:
        if (
            price > support
            and
            distance_support > atr * 0.5
        ):
            long_score += 5
            long_reasons.append(
                "Support təsdiqi"
            )
        if (
            price < resistance
            and
            distance_resistance > atr * 0.5
        ):
            short_score += 5
            short_reasons.append(
                "Resistance təsdiqi"
            )
    # -----------------------------------------------------
    # YUXARI TIMEFRAME
    # -----------------------------------------------------
    confirm_tf = CONFIRM_TF[interval]
    confirmation = higher_confirmation(
        symbol,
        confirm_tf
    )
    if confirmation == "BULLISH":
        long_score += 20
        long_reasons.append(
            f"{ALLOWED_TIMEFRAMES[confirm_tf]} trend bullish"
        )
    elif confirmation == "BEARISH":
        short_score += 20
        short_reasons.append(
            f"{ALLOWED_TIMEFRAMES[confirm_tf]} trend bearish"
        )
    # -----------------------------------------------------
    # FINAL FILTER
    # -----------------------------------------------------
    long_score = min(
        max(long_score, 0),
        100
    )
    short_score = min(
        max(short_score, 0),
        100
    )
    difference = abs(
        long_score -
        short_score
    )
    if (
        long_score >= 75
        and
        long_score > short_score
        and
        difference >= 20
    ):
        signal = "LONG"
        strength = "ÇOX GÜCLÜ"
        reasons = long_reasons
    elif (
        short_score >= 75
        and
        short_score > long_score
        and
        difference >= 20
    ):
        signal = "SHORT"
        strength = "ÇOX GÜCLÜ"
        reasons = short_reasons
    else:
        signal = "WAIT"
        strength = "TƏSDİQ YOXDUR"
        reasons = []
    return {
        "signal": signal,
        "strength": strength,
        "long": long_score,
        "short": short_score,
        "price": price,
        "rsi": rsi,
        "ema9": float(last["EMA9"]),
        "ema21": float(last["EMA21"]),
        "ema50": float(last["EMA50"]),
        "support": support,
        "resistance": resistance,
        "confirmation": confirmation,
        "confirm_tf": confirm_tf,
        "reasons": reasons,
        "df": df.tail(35).copy()
    }, None
# =========================================================
# SVG QRAFİK
# =========================================================
def make_chart(result, symbol, interval):
    df = result["df"].copy()
    width = 900
    height = 520
    left = 60
    right = 30
    top = 80
    bottom = 70
    chart_w = width - left - right
    chart_h = height - top - bottom
    closes = df["close"].astype(float).tolist()
    ema9 = df["EMA9"].astype(float).tolist()
    ema21 = df["EMA21"].astype(float).tolist()
    ema50 = df["EMA50"].astype(float).tolist()
    all_values = (
        closes +
        ema9 +
        ema21 +
        ema50
    )
    minimum = min(all_values)
    maximum = max(all_values)
    margin = (
        maximum - minimum
    ) * 0.08
    minimum -= margin
    maximum += margin
    def x(i):
        if len(closes) <= 1:
            return left
        return (
            left +
            i * chart_w /
            (len(closes) - 1)
        )
    def y(value):
        return (
            top +
            (
                maximum - value
            ) *
            chart_h /
            (
                maximum -
                minimum
            )
        )
    def polyline(values):
        return " ".join(
            f"{x(i):.1f},{y(v):.1f}"
            for i, v in enumerate(values)
        )
    signal = result["signal"]
    if signal == "LONG":
        signal_color = "#00c853"
        signal_text = "LONG"
    elif signal == "SHORT":
        signal_color = "#ff1744"
        signal_text = "SHORT"
    else:
        signal_color = "#9e9e9e"
        signal_text = "WAIT"
    title = html.escape(
        f"{symbol} | {ALLOWED_TIMEFRAMES[interval]}"
    )
    svg = f"""
<svg xmlns="http://www.w3.org/2000/svg"
     width="{width}"
     height="{height}"
     viewBox="0 0 {width} {height}">
<rect width="100%" height="100%"
      fill="#111827"/>
<text x="40" y="38"
      fill="white"
      font-size="25"
      font-family="Arial"
      font-weight="bold">
{title}
</text>
<rect x="700" y="15"
      width="160"
      height="45"
      rx="10"
      fill="{signal_color}"/>
<text x="780" y="45"
      text-anchor="middle"
      fill="white"
      font-size="24"
      font-family="Arial"
      font-weight="bold">
{signal_text}
</text>
<line x1="{left}" y1="{top}"
      x2="{left}" y2="{top + chart_h}"
      stroke="#374151"/>
<line x1="{left}"
      y1="{top + chart_h}"
      x2="{left + chart_w}"
      y2="{top + chart_h}"
      stroke="#374151"/>
<polyline points="{polyline(closes)}"
          fill="none"
          stroke="#ffffff"
          stroke-width="3"/>
<polyline points="{polyline(ema9)}"
          fill="none"
          stroke="#22c55e"
          stroke-width="2"/>
<polyline points="{polyline(ema21)}"
          fill="none"
          stroke="#f59e0b"
          stroke-width="2"/>
<polyline points="{polyline(ema50)}"
          fill="none"
          stroke="#ef4444"
          stroke-width="2"/>
<text x="65" y="500"
      fill="#ffffff"
      font-size="15"
      font-family="Arial">
PRICE
</text>
<text x="130" y="500"
      fill="#22c55e"
      font-size="15"
      font-family="Arial">
EMA9
</text>
<text x="190" y="500"
      fill="#f59e0b"
      font-size="15"
      font-family="Arial">
EMA21
</text>
<text x="260" y="500"
      fill="#ef4444"
      font-size="15"
      font-family="Arial">
EMA50
</text>
<text x="600" y="500"
      fill="white"
      font-size="16"
      font-family="Arial">
Score: {result["long"]}/{result["short"]}
</text>
</svg>
"""
    return svg.encode("utf-8")
# =========================================================
# TELEGRAM
# =========================================================
async def start(update, context):
    await update.message.reply_text(
        "🤖 GÜCLƏNDİRİLMİŞ SIGNAL BOT\n\n"
        "📊 Aktiv seç:\n"
        "/asset XAU/USD\n"
        "/asset BTC/USD\n"
        "/asset EUR/USD\n\n"
        "⏱ Timeframe seç:\n"
        "/tf 1min\n"
        "/tf 5min\n"
        "/tf 15min\n"
        "/tf 30min\n"
        "/tf 1h\n\n"
        "🔎 Analiz:\n"
        "/signal\n\n"
        "⚙️ Seçim:\n"
        "/status\n\n"
        "Bot yalnız güclü uyğunluq olduqda "
        "LONG/SHORT verir.\n\n"
        "📈 Siqnalla birlikdə qrafik də göndərilir."
    )
async def asset(update, context):
    user_id = update.effective_user.id
    if user_id not in user_settings:
        user_settings[user_id] = {
            "symbol": "XAU/USD",
            "interval": "1min"
        }
    if not context.args:
        await update.message.reply_text(
            "Aktiv yaz.\n\n"
            "Məsələn:\n"
            "/asset XAU/USD"
        )
        return
    symbol = " ".join(
        context.args
    ).upper().strip()
    user_settings[user_id]["symbol"] = symbol
    await update.message.reply_text(
        f"✅ Aktiv seçildi:\n\n"
        f"📊 {symbol}\n\n"
        f"İndi timeframe seç:\n"
        f"/tf 1min\n"
        f"/tf 5min\n"
        f"/tf 15min\n"
        f"/tf 30min\n"
        f"/tf 1h"
    )
async def timeframe(update, context):
    user_id = update.effective_user.id
    if user_id not in user_settings:
        user_settings[user_id] = {
            "symbol": "XAU/USD",
            "interval": "1min"
        }
    if not context.args:
        await update.message.reply_text(
            "/tf 1min\n"
            "/tf 5min\n"
            "/tf 15min\n"
            "/tf 30min\n"
            "/tf 1h"
        )
        return
    interval = (
        context.args[0]
        .lower()
        .strip()
    )
    if interval not in ALLOWED_TIMEFRAMES:
        await update.message.reply_text(
            "❌ Dəstəklənən timeframe-lər:\n\n"
            "/tf 1min\n"
            "/tf 5min\n"
            "/tf 15min\n"
            "/tf 30min\n"
            "/tf 1h"
        )
        return
    user_settings[user_id][
        "interval"
    ] = interval
    await update.message.reply_text(
        f"✅ Timeframe seçildi:\n\n"
        f"⏱ {ALLOWED_TIMEFRAMES[interval]}\n\n"
        f"İndi /signal yaz."
    )
async def status(update, context):
    user_id = update.effective_user.id
    settings = user_settings.get(
        user_id,
        {
            "symbol": "XAU/USD",
            "interval": "1min"
        }
    )
    await update.message.reply_text(
        f"⚙️ HAZIRKI SEÇİM\n\n"
        f"📊 Aktiv: {settings['symbol']}\n"
        f"⏱ Timeframe: "
        f"{ALLOWED_TIMEFRAMES[settings['interval']]}\n\n"
        f"🔎 Analiz: /signal"
    )
async def signal(update, context):
    user_id = update.effective_user.id
    settings = user_settings.get(
        user_id,
        {
            "symbol": "XAU/USD",
            "interval": "1min"
        }
    )
    symbol = settings["symbol"]
    interval = settings["interval"]
    await update.message.reply_text(
        f"🔎 ANALİZ EDİLİR...\n\n"
        f"📊 {symbol}\n"
        f"⏱ {ALLOWED_TIMEFRAMES[interval]}\n\n"
        f"EMA 9 / 21 / 50\n"
        f"RSI 14\n"
        f"MACD\n"
        f"ATR\n"
        f"Support / Resistance\n"
        f"Yuxarı timeframe təsdiqi"
    )
    result, error = analyze(
        symbol,
        interval
    )
    if result is None:
        await update.message.reply_text(
            f"❌ ANALİZ ALINMADI\n\n"
            f"Səbəb:\n{error}"
        )
        return
    reasons = ""
    if result["reasons"]:
        reasons = "\n".join(
            "• " + r
            for r in result["reasons"]
        )
    signal_emoji = {
        "LONG": "🟢",
        "SHORT": "🔴",
        "WAIT": "⚪"
    }[result["signal"]]
    message = (
        "━━━━━━━━━━━━━━━━━━\n"
        "📊 SIGNAL RESULT\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        f"📌 Aktiv: {symbol}\n"
        f"⏱ Timeframe: "
        f"{ALLOWED_TIMEFRAMES[interval]}\n\n"
        f"💰 Qiymət: "
        f"{result['price']}\n"
        f"📈 RSI: "
        f"{result['rsi']:.2f}\n\n"
        f"🟢 LONG SCORE: "
        f"{result['long']}/100\n"
        f"🔴 SHORT SCORE: "
        f"{result['short']}/100\n\n"
        f"{signal_emoji} SİQNAL: "
        f"{result['signal']}\n"
        f"💪 Güc: "
        f"{result['strength']}\n\n"
        f"🔎 Yuxarı TF: "
        f"{ALLOWED_TIMEFRAMES[result['confirm_tf']]}\n"
        f"Trend: "
        f"{result['confirmation']}\n"
    )
    if reasons:
        message += (
            "\n✅ TƏSDİQLƏR:\n"
            f"{reasons}\n"
        )
    message += (
        "\n━━━━━━━━━━━━━━━━━━\n"
        "📌 Qrafik aşağıda göndərilir.\n\n"
        "⚠️ Bu texniki analizdir. "
        "Qazanc və 99% dəqiqlik zəmanəti yoxdur."
    )
    await update.message.reply_text(
        message
    )
    # Qrafik
    svg_data = make_chart(
        result,
        symbol,
        interval
    )
    # Telegram SVG-ni şəkil kimi qəbul etmədiyi
    # hallarda fayl kimi göndərilir.
    # Buna görə SVG-ni sənəd kimi göndəririk.
    await update.message.reply_document(
        document=InputFile(
            io.BytesIO(svg_data),
            filename="signal_chart.svg"
        ),
        caption=(
            f"{signal_emoji} {symbol} — "
            f"{result['signal']}\n"
            f"Score: "
            f"{result['long']}/"
            f"{result['short']}"
        )
    )
# =========================================================
# START
# =========================================================
def main():
    if not TELEGRAM_TOKEN:
        raise RuntimeError(
            "TELEGRAM_TOKEN tapılmadı."
        )
    if not TWELVE_DATA_KEY:
        raise RuntimeError(
            "TWELVE_DATA_KEY tapılmadı."
        )
    app = (
        Application
        .builder()
        .token(TELEGRAM_TOKEN)
        .build()
    )
    app.add_handler(
        CommandHandler("start", start)
    )
    app.add_handler(
        CommandHandler("asset", asset)
    )
    app.add_handler(
        CommandHandler("tf", timeframe)
    )
    app.add_handler(
        CommandHandler("status", status)
    )
    app.add_handler(
        CommandHandler("signal", signal)
    )
    print(
        "SIGNAL BOT STARTED"
    )
    app.run_polling()
if __name__ == "__main__":
    main()
