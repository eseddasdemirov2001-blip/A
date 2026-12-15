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
# MENUS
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
            "⬅️ Geri",
            callback_data="back"
        )
    ])
    return InlineKeyboardMarkup(buttons)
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
                "⬅️ Geri",
                callback_data="back"
            )
        ]
    ])
# =========================================================
# GET MARKET DATA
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
        return None, str(e)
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
            "məlumat yoxdur."
        )
    return df, None
# =========================================================
# INDICATORS
# =========================================================
def indicators(df):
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
    # RSI
    change = df["close"].diff()
    gain = change.clip(
        lower=0
    )
    loss = -change.clip(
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
    df = indicators(df)
    last = df.iloc[-1]
    previous = df.iloc[-2]
    call = 0
    put = 0
    # -----------------------------------------------------
    # EMA
    # -----------------------------------------------------
    if last["EMA9"] > last["EMA21"]:
        call += 25
    elif last["EMA9"] < last["EMA21"]:
        put += 25
    # -----------------------------------------------------
    # PRICE
    # -----------------------------------------------------
    if last["close"] > last["EMA21"]:
        call += 15
    elif last["close"] < last["EMA21"]:
        put += 15
    # -----------------------------------------------------
    # RSI
    # -----------------------------------------------------
    rsi = float(last["RSI"])
    if 52 <= rsi <= 68:
        call += 20
    elif 32 <= rsi <= 48:
        put += 20
    # -----------------------------------------------------
    # MACD
    # -----------------------------------------------------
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
    # -----------------------------------------------------
    # LAST CANDLE
    # -----------------------------------------------------
    if last["close"] > last["open"]:
        call += 20
    elif last["close"] < last["open"]:
        put += 20
    # -----------------------------------------------------
    # SIGNAL
    # -----------------------------------------------------
    difference = abs(
        call - put
    )
    if (
        call >= 60
        and call > put
        and difference >= 20
    ):
        signal = "CALL"
    elif (
        put >= 60
        and put > call
        and difference >= 20
    ):
        signal = "PUT"
    else:
        signal = "WAIT"
    return {
        "signal": signal,
        "call": call,
        "put": put,
        "price": float(
            last["close"]
        ),
        "rsi": rsi,
    }, None
# =========================================================
# CREATE SIMPLE PNG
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
    # Arxa fon
    ax.set_facecolor(
        "#101820"
    )
    fig.patch.set_facecolor(
        "#101820"
    )
    # Oxları və çərçivəni gizlət
    ax.axis("off")
    # Başlıq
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
        fontsize=23,
        fontweight="bold",
        color="white",
        transform=ax.transAxes,
    )
    ax.text(
        0.5,
        0.75,
        TIMEFRAMES.get(
            timeframe,
            timeframe
        ),
        ha="center",
        va="center",
        fontsize=18,
        color="white",
        transform=ax.transAxes,
    )
    # =====================================================
    # CALL
    # =====================================================
    if signal == "CALL":
        ax.text(
            0.5,
            0.53,
            "⬆",
            ha="center",
            va="center",
            fontsize=120,
            color="#00e676",
            fontweight="bold",
            transform=ax.transAxes,
        )
        ax.text(
            0.5,
            0.32,
            "CALL",
            ha="center",
            va="center",
            fontsize=42,
            color="#00e676",
            fontweight="bold",
            transform=ax.transAxes,
        )
        ax.text(
            0.5,
            0.23,
            "YUXARI",
            ha="center",
            va="center",
            fontsize=22,
            color="white",
            transform=ax.transAxes,
        )
    # =====================================================
    # PUT
    # =====================================================
    elif signal == "PUT":
        ax.text(
            0.5,
            0.53,
            "⬇",
            ha="center",
            va="center",
            fontsize=120,
            color="#ff1744",
            fontweight="bold",
            transform=ax.transAxes,
        )
        ax.text(
            0.5,
            0.32,
            "PUT",
            ha="center",
            va="center",
            fontsize=42,
            color="#ff1744",
            fontweight="bold",
            transform=ax.transAxes,
        )
        ax.text(
            0.5,
            0.23,
            "AŞAĞI",
            ha="center",
            va="center",
            fontsize=22,
            color="white",
            transform=ax.transAxes,
        )
    # =====================================================
    # WAIT
    # =====================================================
    else:
        ax.text(
            0.5,
            0.53,
            "⏸",
            ha="center",
            va="center",
            fontsize=100,
            color="#ffd600",
            fontweight="bold",
            transform=ax.transAxes,
        )
        ax.text(
            0.5,
            0.32,
            "WAIT",
            ha="center",
            va="center",
            fontsize=42,
            color="#ffd600",
            fontweight="bold",
            transform=ax.transAxes,
        )
        ax.text(
            0.5,
            0.23,
            "GÖZLƏ",
            ha="center",
            va="center",
            fontsize=22,
            color="white",
            transform=ax.transAxes,
        )
    # Qiymət
    ax.text(
        0.5,
        0.12,
        f"Price: {price}",
        ha="center",
        va="center",
        fontsize=15,
        color="white",
        transform=ax.transAxes,
    )
    # Score
    ax.text(
        0.5,
        0.06,
        f"CALL {call_score}   |   PUT {put_score}",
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
# START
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
        "Əvvəl aktiv seç, sonra müddət seç.\n"
        "Daha sonra SİQNAL AL düyməsinə bas.",
        reply_markup=main_menu()
    )
# =========================================================
# CALLBACK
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
    # -----------------------------------------------------
    # ASSET MENU
    # -----------------------------------------------------
    if data == "asset_menu":
        await query.edit_message_text(
            "📊 AKTİV SEÇ:",
            reply_markup=asset_menu()
        )
        return
    # -----------------------------------------------------
    # TIME MENU
    # -----------------------------------------------------
    if data == "time_menu":
        await query.edit_message_text(
            "⏱ MÜDDƏT SEÇ:",
            reply_markup=time_menu()
        )
        return
    # -----------------------------------------------------
    # ASSET
    # -----------------------------------------------------
    if data.startswith("asset:"):
        asset = data.split(
            ":",
            1
        )[1]
        settings["asset"] = asset
        await query.edit_message_text(
            f"✅ Aktiv seçildi:\n\n"
            f"📊 {asset}\n\n"
            f"İndi müddəti seç.",
            reply_markup=time_menu()
        )
        return
    # -----------------------------------------------------
    # TIME
    # -----------------------------------------------------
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
            f"✅ Seçim hazırdır.\n\n"
            f"📊 Aktiv: {asset}\n"
            f"⏱ Müddət: "
            f"{TIMEFRAMES[timeframe]}\n\n"
            f"İndi SİQNAL AL düyməsinə bas.",
            reply_markup=main_menu()
        )
        return
    # -----------------------------------------------------
    # STATUS
    # -----------------------------------------------------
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
    # -----------------------------------------------------
    # BACK
    # -----------------------------------------------------
    if data == "back":
        await query.edit_message_text(
            "🤖 POCKET OPTION SIGNAL BOT\n\n"
            "Seçimlərini et:",
            reply_markup=main_menu()
        )
        return
    # -----------------------------------------------------
    # SIGNAL
    # -----------------------------------------------------
    if data == "signal":
        asset = settings["asset"]
        timeframe = settings["timeframe"]
        if not asset:
            await query.edit_message_text(
                "❌ Əvvəlcə AKTİV SEÇ.",
                reply_markup=main_menu()
            )
            return
        if not timeframe:
            await query.edit_message_text(
                "❌ Əvvəlcə MÜDDƏT SEÇ.",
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
                "❌ Məlumat alınmadı.\n\n"
                f"Səbəb:\n{error}",
                reply_markup=main_menu()
            )
            return
        signal = result["signal"]
        # PNG yarat
        png = create_signal_png(
            asset,
            timeframe,
            signal,
            result["call"],
            result["put"],
            result["price"]
        )
        # Telegrama göndər
        await query.message.reply_photo(
            photo=InputFile(
                png,
                filename="signal.png"
            ),
            caption=(
                f"📊 {asset}\n"
                f"⏱ {TIMEFRAMES[timeframe]}\n\n"
                f"📢 SİQNAL: {signal}\n\n"
                f"CALL score: {result['call']}\n"
                f"PUT score: {result['put']}\n\n"
                "⚠️ Texniki siqnaldır, "
                "qazanc zəmanəti yoxdur."
            ),
            reply_markup=main_menu()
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
        "POCKET OPTION PNG SIGNAL BOT STARTED"
    )
    app.run_polling()
if __name__ == "__main__":
    main()
