import os
import io
import requests
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, InputFile
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
)
# =========================================================
# SETTINGS
# =========================================================
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "")
TWELVE_DATA_KEY = os.getenv("TWELVE_DATA_KEY", "")
# Hər istifadəçinin seçimi burada saxlanılır
user_settings = {}
TIMEFRAMES = {
    "1min": "1 dəqiqə",
    "5min": "5 dəqiqə",
    "15min": "15 dəqiqə",
    "30min": "30 dəqiqə",
}
# Daha yüksək timeframe ilə təsdiq
CONFIRMATION_TF = {
    "1min": "5min",
    "5min": "15min",
    "15min": "30min",
    "30min": "1h",
}
# Pocket Option-da istifadə edə biləcəyin əsas aktivlər
ASSETS = {
    "XAU/USD": "🥇 XAU/USD",
    "EUR/USD": "🇪🇺 EUR/USD",
    "GBP/USD": "🇬🇧 GBP/USD",
    "USD/JPY": "🇯🇵 USD/JPY",
    "AUD/USD": "🇦🇺 AUD/USD",
    "USD/CAD": "🇨🇦 USD/CAD",
    "BTC/USD": "₿ BTC/USD",
    "ETH/USD": "Ξ ETH/USD",
}
# =========================================================
# USER SETTINGS
# =========================================================
def get_user_settings(user_id):
    if user_id not in user_settings:
        user_settings[user_id] = {
            "symbol": None,
            "interval": None,
        }
    return user_settings[user_id]
# =========================================================
# TELEGRAM MENUS
# =========================================================
def main_menu():
    keyboard = [
        [
            InlineKeyboardButton("📊 Aktiv seç", callback_data="choose_asset"),
            InlineKeyboardButton("⏱ Müddət seç", callback_data="choose_tf"),
        ],
        [
            InlineKeyboardButton("🔎 ANALİZ ET", callback_data="analyze"),
        ],
        [
            InlineKeyboardButton("⚙️ Seçimim", callback_data="status"),
        ],
    ]
    return InlineKeyboardMarkup(keyboard)
def asset_menu():
    buttons = []
    row = []
    for symbol, name in ASSETS.items():
        row.append(
            InlineKeyboardButton(
                name,
                callback_data=f"asset:{symbol}"
            )
        )
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    buttons.append([
        InlineKeyboardButton("⬅️ Geri", callback_data="back")
    ])
    return InlineKeyboardMarkup(buttons)
def timeframe_menu():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("1 dəqiqə", callback_data="tf:1min"),
            InlineKeyboardButton("5 dəqiqə", callback_data="tf:5min"),
        ],
        [
            InlineKeyboardButton("15 dəqiqə", callback_data="tf:15min"),
            InlineKeyboardButton("30 dəqiqə", callback_data="tf:30min"),
        ],
        [
            InlineKeyboardButton("⬅️ Geri", callback_data="back"),
        ],
    ])
# =========================================================
# TWELVE DATA
# =========================================================
def get_data(symbol, interval, outputsize=150):
    url = "https://api.twelvedata.com/time_series"
    params = {
        "symbol": symbol,
        "interval": interval,
        "outputsize": outputsize,
        "apikey": TWELVE_DATA_KEY,
        "format": "JSON",
    }
    try:
        response = requests.get(
            url,
            params=params,
            timeout=20
        )
        data = response.json()
    except Exception as e:
        return None, f"API xətası: {e}"
    if "values" not in data:
        message = data.get(
            "message",
            "Qiymət məlumatı alınmadı."
        )
        return None, message
    df = pd.DataFrame(data["values"])
    if len(df) < 60:
        return None, "Analiz üçün kifayət qədər şam yoxdur."
    # Tarix
    if "datetime" in df.columns:
        df["datetime"] = pd.to_datetime(
            df["datetime"],
            errors="coerce"
        )
    # Rəqəmlər
    for column in [
        "open",
        "high",
        "low",
        "close",
    ]:
        df[column] = pd.to_numeric(
            df[column],
            errors="coerce"
        )
    df = df.dropna(
        subset=[
            "open",
            "high",
            "low",
            "close",
        ]
    )
    # Köhnədən yeniyə
    df = df.iloc[::-1].reset_index(drop=True)
    return df, None
# =========================================================
# INDICATORS
# =========================================================
def calculate_indicators(df):
    df = df.copy()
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
    # RSI
    delta = df["close"].diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.rolling(14).mean()
    avg_loss = loss.rolling(14).mean()
    rs = avg_gain / avg_loss.replace(
        0,
        pd.NA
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
    high_low = (
        df["high"] -
        df["low"]
    )
    high_close = (
        df["high"] -
        df["close"].shift()
    ).abs()
    low_close = (
        df["low"] -
        df["close"].shift()
    ).abs()
    true_range = pd.concat(
        [
            high_low,
            high_close,
            low_close,
        ],
        axis=1
    ).max(axis=1)
    df["ATR"] = true_range.rolling(
        14
    ).mean()
    # Support / Resistance
    df["SUPPORT"] = df["low"].rolling(
        30
    ).min()
    df["RESISTANCE"] = df["high"].rolling(
        30
    ).max()
    return df
# =========================================================
# ANALYSIS
# =========================================================
def analyze(symbol, interval):
    df, error = get_data(
        symbol,
        interval,
        150
    )
    if df is None:
        return None, error
    df = calculate_indicators(df)
    last = df.iloc[-1]
    previous = df.iloc[-2]
    long_score = 0
    short_score = 0
    long_reasons = []
    short_reasons = []
    # -----------------------------------------------------
    # EMA TREND
    # -----------------------------------------------------
    if (
        last["EMA9"] >
        last["EMA21"] >
        last["EMA50"]
    ):
        long_score += 25
        long_reasons.append(
            "EMA trend bullish"
        )
    elif (
        last["EMA9"] <
        last["EMA21"] <
        last["EMA50"]
    ):
        short_score += 25
        short_reasons.append(
            "EMA trend bearish"
        )
    # -----------------------------------------------------
    # PRICE / EMA50
    # -----------------------------------------------------
    if last["close"] > last["EMA50"]:
        long_score += 10
        long_reasons.append(
            "Qiymət EMA50 üstündə"
        )
    elif last["close"] < last["EMA50"]:
        short_score += 10
        short_reasons.append(
            "Qiymət EMA50 altında"
        )
    # -----------------------------------------------------
    # RSI
    # -----------------------------------------------------
    rsi = float(last["RSI"])
    if 52 <= rsi <= 68:
        long_score += 15
        long_reasons.append(
            f"RSI bullish ({rsi:.1f})"
        )
    elif 32 <= rsi <= 48:
        short_score += 15
        short_reasons.append(
            f"RSI bearish ({rsi:.1f})"
        )
    # -----------------------------------------------------
    # MACD
    # -----------------------------------------------------
    if (
        last["MACD"] >
        last["MACD_SIGNAL"]
        and
        last["MACD_HIST"] >
        previous["MACD_HIST"]
    ):
        long_score += 20
        long_reasons.append(
            "MACD momentum bullish"
        )
    elif (
        last["MACD"] <
        last["MACD_SIGNAL"]
        and
        last["MACD_HIST"] <
        previous["MACD_HIST"]
    ):
        short_score += 20
        short_reasons.append(
            "MACD momentum bearish"
        )
    # -----------------------------------------------------
    # CANDLE
    # -----------------------------------------------------
    candle_body = (
        last["close"] -
        last["open"]
    )
    if candle_body > 0:
        long_score += 10
        long_reasons.append(
            "Son şam bullish"
        )
    elif candle_body < 0:
        short_score += 10
        short_reasons.append(
            "Son şam bearish"
        )
    # -----------------------------------------------------
    # SUPPORT / RESISTANCE
    # -----------------------------------------------------
    support = float(last["SUPPORT"])
    resistance = float(last["RESISTANCE"])
    price = float(last["close"])
    range_size = resistance - support
    if range_size > 0:
        position = (
            price - support
        ) / range_size
        # Aşağı zonadan LONG üstünlüyü
        if position < 0.35:
            long_score += 10
            long_reasons.append(
                "Qiymət support zonasına yaxındır"
            )
        # Yuxarı zonadan SHORT üstünlüyü
        elif position > 0.65:
            short_score += 10
            short_reasons.append(
                "Qiymət resistance zonasına yaxındır"
            )
    # -----------------------------------------------------
    # SIGNAL
    # -----------------------------------------------------
    difference = abs(
        long_score -
        short_score
    )
    if (
        long_score >= 70
        and
        long_score > short_score
        and
        difference >= 20
    ):
        signal = "🟢 CALL"
        strength = "GÜCLÜ"
        reasons = long_reasons
    elif (
        short_score >= 70
        and
        short_score > long_score
        and
        difference >= 20
    ):
        signal = "🔴 PUT"
        strength = "GÜCLÜ"
        reasons = short_reasons
    else:
        signal = "⚪ WAIT"
        strength = "QARIŞIQ"
        reasons = []
    return {
        "df": df,
        "signal": signal,
        "strength": strength,
        "long_score": long_score,
        "short_score": short_score,
        "difference": difference,
        "price": price,
        "rsi": rsi,
        "support": support,
        "resistance": resistance,
        "reasons": reasons,
    }, None
# =========================================================
# HIGHER TIMEFRAME CONFIRMATION
# =========================================================
def confirmation_score(symbol, interval):
    higher_tf = CONFIRMATION_TF.get(
        interval
    )
    if not higher_tf:
        return 0, "Təsdiq yoxdur"
    df, error = get_data(
        symbol,
        higher_tf,
        100
    )
    if df is None:
        return 0, "Yuxarı timeframe alınmadı"
    df = calculate_indicators(df)
    last = df.iloc[-1]
    if (
        last["EMA9"] >
        last["EMA21"] >
        last["EMA50"]
    ):
        return 1, "Yuxarı TF bullish"
    if (
        last["EMA9"] <
        last["EMA21"] <
        last["EMA50"]
    ):
        return -1, "Yuxarı TF bearish"
    return 0, "Yuxarı TF qarışıq"
# =========================================================
# CHART
# =========================================================
def create_chart(result, symbol, interval):
    df = result["df"].tail(60).copy()
    fig, ax = plt.subplots(
        figsize=(11, 6)
    )
    # Tarix varsa
    if "datetime" in df.columns:
        x = df["datetime"]
        ax.plot(
            x,
            df["close"],
            label="Price",
            linewidth=2
        )
        ax.plot(
            x,
            df["EMA9"],
            label="EMA 9",
            linewidth=1.3
        )
        ax.plot(
            x,
            df["EMA21"],
            label="EMA 21",
            linewidth=1.3
        )
        ax.plot(
            x,
            df["EMA50"],
            label="EMA 50",
            linewidth=1.3
        )
        ax.xaxis.set_major_formatter(
            mdates.DateFormatter("%H:%M")
        )
    else:
        x = range(len(df))
        ax.plot(
            x,
            df["close"],
            label="Price",
            linewidth=2
        )
        ax.plot(
            x,
            df["EMA9"],
            label="EMA 9"
        )
        ax.plot(
            x,
            df["EMA21"],
            label="EMA 21"
        )
        ax.plot(
            x,
            df["EMA50"],
            label="EMA 50"
        )
    # Support
    ax.axhline(
        result["support"],
        linestyle="--",
        linewidth=1,
        label="Support"
    )
    # Resistance
    ax.axhline(
        result["resistance"],
        linestyle="--",
        linewidth=1,
        label="Resistance"
    )
    # Signal başlığı
    title = (
        f"Pocket Option Signal | "
        f"{symbol} | {TIMEFRAMES.get(interval, interval)}\n"
        f"{result['signal']} | "
        f"LONG {result['long_score']} | "
        f"SHORT {result['short_score']} | "
        f"RSI {result['rsi']:.1f}"
    )
    ax.set_title(
        title,
        fontsize=13,
        fontweight="bold"
    )
    ax.set_xlabel("Time")
    ax.set_ylabel("Price")
    ax.grid(
        True,
        alpha=0.25
    )
    ax.legend(
        loc="best"
    )
    fig.autofmt_xdate()
    plt.tight_layout()
    image_buffer = io.BytesIO()
    plt.savefig(
        image_buffer,
        format="png",
        dpi=150,
        bbox_inches="tight"
    )
    plt.close(fig)
    image_buffer.seek(0)
    return image_buffer
# =========================================================
# /START
# =========================================================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    get_user_settings(user_id)
    text = (
        "🤖 POCKET OPTION SIGNAL BOT\n\n"
        "Buradan aktiv və müddəti seç.\n\n"
        "📊 Aktiv → Pocket Option-da işlətmək "
        "istədiyin bazarı seç.\n\n"
        "⏱ Müddət → əməliyyat müddətini seç.\n\n"
        "Sonra 🔎 ANALİZ ET düyməsinə bas."
    )
    await update.message.reply_text(
        text,
        reply_markup=main_menu()
    )
# =========================================================
# CALLBACKS
# =========================================================
async def button_handler(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    settings = get_user_settings(
        user_id
    )
    data = query.data
    # -----------------------------------------------------
    # ASSET MENU
    # -----------------------------------------------------
    if data == "choose_asset":
        await query.edit_message_text(
            "📊 AKTİV SEÇ:\n\n"
            "Pocket Option-da istifadə edəcəyin "
            "aktivi seç:",
            reply_markup=asset_menu()
        )
        return
    # -----------------------------------------------------
    # TIMEFRAME MENU
    # -----------------------------------------------------
    if data == "choose_tf":
        await query.edit_message_text(
            "⏱ MÜDDƏT SEÇ:\n\n"
            "Pocket Option əməliyyat müddətini seç:",
            reply_markup=timeframe_menu()
        )
        return
    # -----------------------------------------------------
    # ASSET SELECTED
    # -----------------------------------------------------
    if data.startswith("asset:"):
        symbol = data.split(
            ":",
            1
        )[1]
        settings["symbol"] = symbol
        await query.edit_message_text(
            f"✅ Aktiv seçildi:\n\n"
            f"📊 {ASSETS.get(symbol, symbol)}\n\n"
            f"İndi müddəti seç.",
            reply_markup=timeframe_menu()
        )
        return
    # -----------------------------------------------------
    # TIMEFRAME SELECTED
    # -----------------------------------------------------
    if data.startswith("tf:"):
        interval = data.split(
            ":",
            1
        )[1]
        settings["interval"] = interval
        symbol_text = (
            settings["symbol"]
            if settings["symbol"]
            else "Seçilməyib"
        )
        await query.edit_message_text(
            f"✅ Müddət seçildi:\n\n"
            f"📊 Aktiv: {symbol_text}\n"
            f"⏱ Müddət: {TIMEFRAMES[interval]}\n\n"
            f"İndi 🔎 ANALİZ ET düyməsinə bas.",
            reply_markup=main_menu()
        )
        return
    # -----------------------------------------------------
    # STATUS
    # -----------------------------------------------------
    if data == "status":
        symbol = settings["symbol"] or "Seçilməyib"
        interval = settings["interval"]
        interval_text = (
            TIMEFRAMES.get(
                interval,
                "Seçilməyib"
            )
            if interval
            else "Seçilməyib"
        )
        await query.edit_message_text(
            "⚙️ HAZIRKI SEÇİM\n\n"
            f"📊 Aktiv: {symbol}\n"
            f"⏱ Müddət: {interval_text}",
            reply_markup=main_menu()
        )
        return
    # -----------------------------------------------------
    # BACK
    # -----------------------------------------------------
    if data == "back":
        await query.edit_message_text(
            "🤖 POCKET OPTION SIGNAL BOT\n\n"
            "Seçimlərini buradan et:",
            reply_markup=main_menu()
        )
        return
    # -----------------------------------------------------
    # ANALYZE
    # -----------------------------------------------------
    if data == "analyze":
        symbol = settings["symbol"]
        interval = settings["interval"]
        if not symbol:
            await query.edit_message_text(
                "❌ Əvvəlcə aktiv seç.\n\n"
                "📊 Aktiv seç düyməsinə bas.",
                reply_markup=main_menu()
            )
            return
        if not interval:
            await query.edit_message_text(
                "❌ Əvvəlcə müddət seç.\n\n"
                "⏱ Müddət seç düyməsinə bas.",
                reply_markup=main_menu()
            )
            return
        await query.edit_message_text(
            "🔎 ANALİZ GEDİR...\n\n"
            f"📊 {symbol}\n"
            f"⏱ {TIMEFRAMES[interval]}\n\n"
            "EMA + RSI + MACD + ATR + "
            "Support/Resistance + trend təsdiqi yoxlanılır..."
        )
        result, error = analyze(
            symbol,
            interval
        )
        if result is None:
            await query.message.reply_text(
                "❌ ANALİZ ALINMADI\n\n"
                f"Səbəb:\n{error}\n\n"
                "Aktivin Twelve Data tərəfindən "
                "dəstəkləndiyini və API limitini yoxla.",
                reply_markup=main_menu()
            )
            return
        # Higher timeframe confirmation
        confirmation, confirmation_text = (
            confirmation_score(
                symbol,
                interval
            )
        )
        # Əsas siqnala confirmation tətbiq et
        original_signal = result["signal"]
        if original_signal == "🟢 CALL":
            if confirmation == -1:
                result["signal"] = "⚪ WAIT"
                result["strength"] = "QARIŞIQ"
                result["reasons"] = []
        elif original_signal == "🔴 PUT":
            if confirmation == 1:
                result["signal"] = "⚪ WAIT"
                result["strength"] = "QARIŞIQ"
                result["reasons"] = []
        # Chart
        chart = create_chart(
            result,
            symbol,
            interval
        )
        # Signal text
        reasons_text = ""
        if result["reasons"]:
            reasons_text = (
                "\n\n📌 Təsdiqlər:\n"
                +
                "\n".join(
                    "• " + x
                    for x in result["reasons"]
                )
            )
        message = (
            f"📊 {symbol}\n"
            f"⏱ Müddət: {TIMEFRAMES[interval]}\n\n"
            f"💰 Qiymət: "
            f"{result['price']:.5f}\n"
            f"RSI: "
            f"{result['rsi']:.2f}\n\n"
            f"🟢 CALL score: "
            f"{result['long_score']}/100\n"
            f"🔴 PUT score: "
            f"{result['short_score']}/100\n"
            f"📐 Fərq: "
            f"{result['difference']}\n\n"
            f"📢 SİQNAL: "
            f"{result['signal']}\n"
            f"💪 Güc: "
            f"{result['strength']}\n\n"
            f"🔭 Yuxarı TF: "
            f"{confirmation_text}"
            f"{reasons_text}\n\n"
            "⚠️ Bu texniki analiz siqnalıdır. "
            "Qazanc və dəqiqlik zəmanəti yoxdur."
        )
        await query.message.reply_photo(
            photo=InputFile(
                chart,
                filename="pocket_option_signal.png"
            ),
            caption=message,
            reply_markup=main_menu()
        )
        return
# =========================================================
# /STATUS COMMAND
# =========================================================
async def status_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    user_id = update.effective_user.id
    settings = get_user_settings(
        user_id
    )
    symbol = (
        settings["symbol"]
        or "Seçilməyib"
    )
    interval = settings["interval"]
    interval_text = (
        TIMEFRAMES.get(
            interval,
            "Seçilməyib"
        )
        if interval
        else "Seçilməyib"
    )
    await update.message.reply_text(
        "⚙️ HAZIRKI SEÇİM\n\n"
        f"📊 Aktiv: {symbol}\n"
        f"⏱ Müddət: {interval_text}",
        reply_markup=main_menu()
    )
# =========================================================
# MAIN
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
        CommandHandler(
            "start",
            start
        )
    )
    app.add_handler(
        CommandHandler(
            "status",
            status_command
        )
    )
    app.add_handler(
        CallbackQueryHandler(
            button_handler
        )
    )
    print(
        "POCKET OPTION SIGNAL BOT STARTED"
    )
    app.run_polling()
if __name__ == "__main__":
    main()
