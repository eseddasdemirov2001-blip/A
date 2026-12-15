import os
import io
import requests
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InputFile,
)
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
)
# =========================================================
# API
# =========================================================
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "")
TWELVE_DATA_KEY = os.getenv("TWELVE_DATA_KEY", "")
# =========================================================
# SETTINGS
# =========================================================
user_settings = {}
TIMEFRAMES = {
    "1min": "1 DƏQİQƏ",
    "5min": "5 DƏQİQƏ",
    "15min": "15 DƏQİQƏ",
    "30min": "30 DƏQİQƏ",
}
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
def get_settings(user_id):
    if user_id not in user_settings:
        user_settings[user_id] = {
            "asset": None,
            "timeframe": None,
        }
    return user_settings[user_id]
# =========================================================
# MAIN MENU
# =========================================================
def main_menu():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "📊 AKTİV SEÇ",
                callback_data="asset_menu"
            )
        ],
        [
            InlineKeyboardButton(
                "⏱ MÜDDƏT SEÇ",
                callback_data="time_menu"
            )
        ],
        [
            InlineKeyboardButton(
                "🔎 SİQNAL AL",
                callback_data="signal"
            )
        ],
        [
            InlineKeyboardButton(
                "⚙️ SEÇİMİM",
                callback_data="status"
            )
        ],
    ])
# =========================================================
# AFTER SIGNAL MENU
# =========================================================
def after_signal_menu():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "🔄 YENİ SİQNAL",
                callback_data="new_signal"
            )
        ],
        [
            InlineKeyboardButton(
                "📊 AKTİVİ DƏYİŞ",
                callback_data="asset_menu"
            ),
            InlineKeyboardButton(
                "⏱ MÜDDƏTİ DƏYİŞ",
                callback_data="time_menu"
            ),
        ],
        [
            InlineKeyboardButton(
                "🔎 EYNİ SEÇİMLƏ ANALİZ",
                callback_data="signal"
            )
        ],
    ])
# =========================================================
# ASSET MENU
# =========================================================
def asset_menu():
    buttons = []
    row = []
    for asset, title in ASSETS.items():
        row.append(
            InlineKeyboardButton(
                title,
                callback_data=f"asset:{asset}"
            )
        )
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    buttons.append([
        InlineKeyboardButton(
            "⬅️ ƏSAS MENYU",
            callback_data="back"
        )
    ])
    return InlineKeyboardMarkup(buttons)
# =========================================================
# TIME MENU
# =========================================================
def time_menu():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "1 DƏQİQƏ",
                callback_data="time:1min"
            ),
            InlineKeyboardButton(
                "5 DƏQİQƏ",
                callback_data="time:5min"
            ),
        ],
        [
            InlineKeyboardButton(
                "15 DƏQİQƏ",
                callback_data="time:15min"
            ),
            InlineKeyboardButton(
                "30 DƏQİQƏ",
                callback_data="time:30min"
            ),
        ],
        [
            InlineKeyboardButton(
                "⬅️ ƏSAS MENYU",
                callback_data="back"
            )
        ],
    ])
# =========================================================
# MARKET DATA
# =========================================================
def get_data(asset, timeframe):
    url = "https://api.twelvedata.com/time_series"
    params = {
        "symbol": asset,
        "interval": timeframe,
        "outputsize": 100,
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
        return None, f"API xətası: {e}"
    if "values" not in data:
        return None, data.get(
            "message",
            "Market məlumatı alınmadı."
        )
    df = pd.DataFrame(
        data["values"]
    )
    for column in [
        "open",
        "high",
        "low",
        "close"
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
            "close"
        ]
    )
    df = df.iloc[::-1].reset_index(
        drop=True
    )
    if len(df) < 30:
        return None, (
            "Analiz üçün kifayət qədər "
            "şam məlumatı yoxdur."
        )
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
    gain = delta.clip(
        lower=0
    )
    loss = -delta.clip(
        upper=0
    )
    avg_gain = gain.rolling(
        14
    ).mean()
    avg_loss = loss.rolling(
        14
    ).mean()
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
    return df
# =========================================================
# ANALYSIS
# =========================================================
def analyze(asset, timeframe):
    df, error = get_data(
        asset,
        timeframe
    )
    if df is None:
        return None, error
    df = calculate_indicators(df)
    last = df.iloc[-1]
    previous = df.iloc[-2]
    call = 0
    put = 0
    # EMA trend
    if (
        last["EMA9"] >
        last["EMA21"] >
        last["EMA50"]
    ):
        call += 30
    elif (
        last["EMA9"] <
        last["EMA21"] <
        last["EMA50"]
    ):
        put += 30
    elif last["EMA9"] > last["EMA21"]:
        call += 15
    elif last["EMA9"] < last["EMA21"]:
        put += 15
    # Price vs EMA21
    if last["close"] > last["EMA21"]:
        call += 15
    elif last["close"] < last["EMA21"]:
        put += 15
    # RSI
    rsi = float(last["RSI"])
    if 50 < rsi < 70:
        call += 20
    elif 30 < rsi < 50:
        put += 20
    # MACD
    if (
        last["MACD"] >
        last["MACD_SIGNAL"]
    ):
        call += 20
    elif (
        last["MACD"] <
        last["MACD_SIGNAL"]
    ):
        put += 20
    # MACD momentum
    if (
        last["MACD"] >
        previous["MACD"]
    ):
        call += 10
    elif (
        last["MACD"] <
        previous["MACD"]
    ):
        put += 10
    # Last candle
    if last["close"] > last["open"]:
        call += 10
    elif last["close"] < last["open"]:
        put += 10
    # Signal
    difference = abs(
        call - put
    )
    if (
        call >= 60
        and call > put
        and difference >= 15
    ):
        signal = "CALL"
    elif (
        put >= 60
        and put > call
        and difference >= 15
    ):
        signal = "PUT"
    else:
        signal = "WAIT"
    return {
        "signal": signal,
        "call": call,
        "put": put,
        "price": float(last["close"]),
        "rsi": rsi,
    }, None
# =========================================================
# CREATE PNG
# =========================================================
def create_signal_png(
    asset,
    timeframe,
    signal,
    call_score,
    put_score,
    price
):
    fig, ax = plt.subplots(
        figsize=(8, 8)
    )
    fig.patch.set_facecolor(
        "#101820"
    )
    ax.set_facecolor(
        "#101820"
    )
    ax.axis("off")
    # Title
    ax.text(
        0.5,
        0.90,
        "POCKET OPTION",
        ha="center",
        va="center",
        fontsize=25,
        fontweight="bold",
        color="white",
        transform=ax.transAxes,
    )
    ax.text(
        0.5,
        0.82,
        asset,
        ha="center",
        va="center",
        fontsize=22,
        fontweight="bold",
        color="white",
        transform=ax.transAxes,
    )
    ax.text(
        0.5,
        0.75,
        TIMEFRAMES[timeframe],
        ha="center",
        va="center",
        fontsize=17,
        color="white",
        transform=ax.transAxes,
    )
    # CALL
    if signal == "CALL":
        ax.text(
            0.5,
            0.53,
            "↑",
            ha="center",
            va="center",
            fontsize=150,
            fontweight="bold",
            color="#00e676",
            transform=ax.transAxes,
        )
        ax.text(
            0.5,
            0.30,
            "CALL",
            ha="center",
            va="center",
            fontsize=45,
            fontweight="bold",
            color="#00e676",
            transform=ax.transAxes,
        )
        ax.text(
            0.5,
            0.22,
            "YUXARI",
            ha="center",
            va="center",
            fontsize=20,
            color="white",
            transform=ax.transAxes,
        )
    # PUT
    elif signal == "PUT":
        ax.text(
            0.5,
            0.53,
            "↓",
            ha="center",
            va="center",
            fontsize=150,
            fontweight="bold",
            color="#ff1744",
            transform=ax.transAxes,
        )
        ax.text(
            0.5,
            0.30,
            "PUT",
            ha="center",
            va="center",
            fontsize=45,
            fontweight="bold",
            color="#ff1744",
            transform=ax.transAxes,
        )
        ax.text(
            0.5,
            0.22,
            "AŞAĞI",
            ha="center",
            va="center",
            fontsize=20,
            color="white",
            transform=ax.transAxes,
        )
    # WAIT
    else:
        ax.text(
            0.5,
            0.53,
            "—",
            ha="center",
            va="center",
            fontsize=130,
            fontweight="bold",
            color="#ffd600",
            transform=ax.transAxes,
        )
        ax.text(
            0.5,
            0.30,
            "WAIT",
            ha="center",
            va="center",
            fontsize=45,
            fontweight="bold",
            color="#ffd600",
            transform=ax.transAxes,
        )
        ax.text(
            0.5,
            0.22,
            "GÖZLƏ",
            ha="center",
            va="center",
            fontsize=20,
            color="white",
            transform=ax.transAxes,
        )
    # Price
    ax.text(
        0.5,
        0.12,
        f"PRICE: {price}",
        ha="center",
        va="center",
        fontsize=15,
        color="white",
        transform=ax.transAxes,
    )
    # Scores
    ax.text(
        0.5,
        0.06,
        f"CALL {call_score}  |  PUT {put_score}",
        ha="center",
        va="center",
        fontsize=14,
        color="#cccccc",
        transform=ax.transAxes,
    )
    buffer = io.BytesIO()
    plt.savefig(
        buffer,
        format="png",
        dpi=150,
        bbox_inches="tight",
        facecolor=fig.get_facecolor()
    )
    plt.close(fig)
    buffer.seek(0)
    return buffer
# =========================================================
# /START
# =========================================================
async def start(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    get_settings(
        update.effective_user.id
    )
    await update.message.reply_text(
        "🤖 POCKET OPTION SIGNAL BOT\n\n"
        "Aktiv və müddəti seç.\n"
        "Sonra SİQNAL AL düyməsinə bas.",
        reply_markup=main_menu()
    )
# =========================================================
# CALLBACK HANDLER
# =========================================================
async def callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    settings = get_settings(
        user_id
    )
    data = query.data
    # Asset menu
    if data == "asset_menu":
        await query.edit_message_text(
            "📊 AKTİV SEÇ:",
            reply_markup=asset_menu()
        )
        return
    # Time menu
    if data == "time_menu":
        await query.edit_message_text(
            "⏱ MÜDDƏT SEÇ:",
            reply_markup=time_menu()
        )
        return
    # Asset selected
    if data.startswith("asset:"):
        asset = data.split(
            ":",
            1
        )[1]
        settings["asset"] = asset
        await query.edit_message_text(
            f"✅ AKTİV SEÇİLDİ\n\n"
            f"📊 {asset}\n\n"
            f"İndi müddəti seç.",
            reply_markup=time_menu()
        )
        return
    # Time selected
    if data.startswith("time:"):
        timeframe = data.split(
            ":",
            1
        )[1]
        settings["timeframe"] = timeframe
        asset = (
            settings["asset"]
            or "Seçilməyib"
        )
        await query.edit_message_text(
            f"✅ SEÇİM HAZIRDIR\n\n"
            f"📊 {asset}\n"
            f"⏱ {TIMEFRAMES[timeframe]}\n\n"
            f"İndi SİQNAL AL düyməsinə bas.",
            reply_markup=main_menu()
        )
        return
    # Status
    if data == "status":
        asset = (
            settings["asset"]
            or "Seçilməyib"
        )
        timeframe = settings["timeframe"]
        time_text = (
            TIMEFRAMES.get(
                timeframe,
                "Seçilməyib"
            )
            if timeframe
            else "Seçilməyib"
        )
        await query.edit_message_text(
            "⚙️ HAZIRKI SEÇİM\n\n"
            f"📊 Aktiv: {asset}\n"
            f"⏱ Müddət: {time_text}",
            reply_markup=main_menu()
        )
        return
    # Back
    if data == "back":
        await query.edit_message_text(
            "🤖 POCKET OPTION SIGNAL BOT\n\n"
            "Seçimlərini et:",
            reply_markup=main_menu()
        )
        return
    # New signal
    if data == "new_signal":
        await query.edit_message_text(
            "🔄 YENİ SİQNAL\n\n"
            "Aktivi və müddəti dəyişə bilərsən.\n"
            "Dəyişmək istəmirsənsə, "
            "EYNİ SEÇİMLƏ ANALİZ düyməsinə bas.",
            reply_markup=after_signal_menu()
        )
        return
    # Signal
    if data == "signal":
        asset = settings["asset"]
        timeframe = settings["timeframe"]
        if not asset:
            await query.edit_message_text(
                "❌ Əvvəlcə aktiv seç.",
                reply_markup=main_menu()
            )
            return
        if not timeframe:
            await query.edit_message_text(
                "❌ Əvvəlcə müddət seç.",
                reply_markup=main_menu()
            )
            return
        await query.edit_message_text(
            "🔎 ANALİZ EDİLİR...\n\n"
            f"📊 {asset}\n"
            f"⏱ {TIMEFRAMES[timeframe]}"
        )
        result, error = analyze(
            asset,
            timeframe
        )
        if result is None:
            await query.message.reply_text(
                "❌ SİQNAL ALINMADI\n\n"
                f"Səbəb:\n{error}",
                reply_markup=main_menu()
            )
            return
        signal = result["signal"]
        png = create_signal_png(
            asset,
            timeframe,
            signal,
            result["call"],
            result["put"],
            result["price"]
        )
        await query.message.reply_photo(
            photo=InputFile(
                png,
                filename="signal.png"
            ),
            caption=(
                f"📊 {asset}\n"
                f"⏱ {TIMEFRAMES[timeframe]}\n\n"
                f"📢 SİQNAL: {signal}\n\n"
                f"🟢 CALL: {result['call']}\n"
                f"🔴 PUT: {result['put']}\n\n"
                "⚠️ Texniki analizdir; "
                "qazanc zəmanəti yoxdur."
            ),
            reply_markup=after_signal_menu()
        )
        return
# =========================================================
# STATUS COMMAND
# =========================================================
async def status_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    settings = get_settings(
        update.effective_user.id
    )
    asset = (
        settings["asset"]
        or "Seçilməyib"
    )
    timeframe = settings["timeframe"]
    time_text = (
        TIMEFRAMES.get(
            timeframe,
            "Seçilməyib"
        )
        if timeframe
        else "Seçilməyib"
    )
    await update.message.reply_text(
        "⚙️ HAZIRKI SEÇİM\n\n"
        f"📊 Aktiv: {asset}\n"
        f"⏱ Müddət: {time_text}",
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
            callback
        )
    )
    print(
        "POCKET OPTION SIGNAL BOT STARTED"
    )
    app.run_polling()
if __name__ == "__main__":
    main()
