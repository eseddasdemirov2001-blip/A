import os
import io
import requests
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, InputFile
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
)


# =========================
# API
# =========================

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
TWELVE_DATA_KEY = os.getenv("TWELVE_DATA_KEY")


# =========================
# USER SETTINGS
# =========================

user_settings = {}


TIMEFRAMES = {
    "1min": "1min",
    "5min": "5min",
    "15min": "15min",
    "30min": "30min",
}


ASSETS = {
    "XAU/USD": "XAU/USD",
    "EUR/USD": "EUR/USD",
    "GBP/USD": "GBP/USD",
    "USD/JPY": "USD/JPY",
    "AUD/USD": "AUD/USD",
    "USD/CAD": "USD/CAD",
    "BTC/USD": "BTC/USD",
    "ETH/USD": "ETH/USD",
}


# =========================
# SETTINGS
# =========================

def get_settings(user_id):
    if user_id not in user_settings:
        user_settings[user_id] = {
            "asset": "XAU/USD",
            "timeframe": "1min",
        }

    return user_settings[user_id]


# =========================
# MENUS
# =========================

def main_menu():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "📊 AKTİVİ DƏYİŞ",
                callback_data="asset_menu"
            )
        ],
        [
            InlineKeyboardButton(
                "⏱ MÜDDƏTİ DƏYİŞ",
                callback_data="time_menu"
            )
        ],
        [
            InlineKeyboardButton(
                "🔎 SİQNAL AL",
                callback_data="signal"
            )
        ],
    ])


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


def asset_menu():
    buttons = []

    for name in ASSETS:
        buttons.append([
            InlineKeyboardButton(
                name,
                callback_data=f"asset:{name}"
            )
        ])

    buttons.append([
        InlineKeyboardButton(
            "⬅️ GERİ",
            callback_data="back"
        )
    ])

    return InlineKeyboardMarkup(buttons)


def time_menu():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "1 dəqiqə",
                callback_data="time:1min"
            )
        ],
        [
            InlineKeyboardButton(
                "5 dəqiqə",
                callback_data="time:5min"
            )
        ],
        [
            InlineKeyboardButton(
                "15 dəqiqə",
                callback_data="time:15min"
            )
        ],
        [
            InlineKeyboardButton(
                "30 dəqiqə",
                callback_data="time:30min"
            )
        ],
        [
            InlineKeyboardButton(
                "⬅️ GERİ",
                callback_data="back"
            )
        ],
    ])


# =========================
# TWELVE DATA
# =========================

def get_data(asset, timeframe):

    url = "https://api.twelvedata.com/time_series"

    params = {
        "symbol": asset,
        "interval": timeframe,
        "outputsize": 100,
        "apikey": TWELVE_DATA_KEY,
        "format": "JSON",
    }

    response = requests.get(
        url,
        params=params,
        timeout=20
    )

    data = response.json()

    if "values" not in data:
        error = data.get(
            "message",
            "Twelve Data məlumat qaytarmadı."
        )

        raise Exception(error)

    df = pd.DataFrame(data["values"])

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

    df = df.sort_values("datetime")
    df = df.reset_index(drop=True)

    return df


# =========================
# INDICATORS
# =========================

def calculate_indicators(df):

    df["ema9"] = df["close"].ewm(
        span=9,
        adjust=False
    ).mean()

    df["ema21"] = df["close"].ewm(
        span=21,
        adjust=False
    ).mean()

    df["ema50"] = df["close"].ewm(
        span=50,
        adjust=False
    ).mean()

    # RSI
    delta = df["close"].diff()

    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)

    avg_gain = gain.rolling(14).mean()
    avg_loss = loss.rolling(14).mean()

    rs = avg_gain / avg_loss.replace(0, pd.NA)

    df["rsi"] = 100 - (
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

    df["macd"] = ema12 - ema26

    df["signal"] = df["macd"].ewm(
        span=9,
        adjust=False
    ).mean()

    df["hist"] = (
        df["macd"] -
        df["signal"]
    )

    return df


# =========================
# ANALYSIS
# =========================

def analyze(asset, timeframe):

    df = get_data(
        asset,
        timeframe
    )

    df = calculate_indicators(df)

    last = df.iloc[-1]
    previous = df.iloc[-2]

    call_score = 0
    put_score = 0

    # EMA trend
    if (
        last["ema9"] >
        last["ema21"] >
        last["ema50"]
    ):
        call_score += 30

    elif (
        last["ema9"] <
        last["ema21"] <
        last["ema50"]
    ):
        put_score += 30

    elif last["ema9"] > last["ema21"]:
        call_score += 15

    elif last["ema9"] < last["ema21"]:
        put_score += 15

    # Price / EMA21
    if last["close"] > last["ema21"]:
        call_score += 15

    elif last["close"] < last["ema21"]:
        put_score += 15

    # RSI
    rsi = float(last["rsi"])

    if 50 < rsi < 70:
        call_score += 20

    elif 30 < rsi < 50:
        put_score += 20

    elif rsi >= 70:
        put_score -= 10

    elif rsi <= 30:
        put_score -= 10

    # MACD
    if last["macd"] > last["signal"]:
        call_score += 20

    elif last["macd"] < last["signal"]:
        put_score += 20

    # MACD momentum
    if last["hist"] > previous["hist"]:
        call_score += 10

    elif last["hist"] < previous["hist"]:
        put_score += 10

    # Candle
    if last["close"] > last["open"]:
        call_score += 10

    elif last["close"] < last["open"]:
        put_score += 10

    # Final decision
    difference = abs(
        call_score - put_score
    )

    if (
        call_score >= 60
        and call_score > put_score
        and difference >= 15
    ):
        signal = "CALL"

    elif (
        put_score >= 60
        and put_score > call_score
        and difference >= 15
    ):
        signal = "PUT"

    else:
        signal = "WAIT"

    return {
        "signal": signal,
        "price": float(last["close"]),
        "call_score": call_score,
        "put_score": put_score,
        "rsi": rsi,
    }


# =========================
# PNG
# =========================

def create_signal_png(
    asset,
    timeframe,
    result
):

    signal = result["signal"]

    fig, ax = plt.subplots(
        figsize=(8, 4.5)
    )

    fig.patch.set_facecolor("#111111")
    ax.set_facecolor("#111111")

    ax.axis("off")

    ax.text(
        0.5,
        0.88,
        "POCKET OPTION",
        ha="center",
        va="center",
        fontsize=22,
        color="white",
        fontweight="bold",
        transform=ax.transAxes
    )

    ax.text(
        0.5,
        0.73,
        f"{asset}   •   {timeframe}",
        ha="center",
        va="center",
        fontsize=15,
        color="white",
        transform=ax.transAxes
    )

    if signal == "CALL":

        ax.text(
            0.5,
            0.45,
            "↑",
            ha="center",
            va="center",
            fontsize=95,
            color="green",
            fontweight="bold",
            transform=ax.transAxes
        )

        ax.text(
            0.5,
            0.18,
            "CALL / YUXARI",
            ha="center",
            va="center",
            fontsize=22,
            color="green",
            fontweight="bold",
            transform=ax.transAxes
        )

    elif signal == "PUT":

        ax.text(
            0.5,
            0.45,
            "↓",
            ha="center",
            va="center",
            fontsize=95,
            color="red",
            fontweight="bold",
            transform=ax.transAxes
        )

        ax.text(
            0.5,
            0.18,
            "PUT / AŞAĞI",
            ha="center",
            va="center",
            fontsize=22,
            color="red",
            fontweight="bold",
            transform=ax.transAxes
        )

    else:

        ax.text(
            0.5,
            0.45,
            "—",
            ha="center",
            va="center",
            fontsize=95,
            color="gold",
            fontweight="bold",
            transform=ax.transAxes
        )

        ax.text(
            0.5,
            0.18,
            "WAIT / GÖZLƏ",
            ha="center",
            va="center",
            fontsize=22,
            color="gold",
            fontweight="bold",
            transform=ax.transAxes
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


# =========================
# SIGNAL SENDING
# =========================

async def send_signal_result(
    query,
    settings
):

    asset = settings["asset"]
    timeframe = settings["timeframe"]

    try:

        await query.edit_message_text(
            f"🔎 ANALİZ EDİLİR...\n\n"
            f"📊 Aktiv: {asset}\n"
            f"⏱ Müddət: {timeframe}\n\n"
            f"Bir neçə saniyə gözlə."
        )

        result = analyze(
            asset,
            timeframe
        )

        image = create_signal_png(
            asset,
            timeframe,
            result
        )

        signal = result["signal"]

        if signal == "CALL":
            text = (
                "🟢 CALL / YUXARI\n\n"
                f"📊 {asset}\n"
                f"⏱ {timeframe}\n"
                f"💰 Qiymət: {result['price']}\n"
                f"📈 CALL balı: {result['call_score']}\n"
                f"📉 PUT balı: {result['put_score']}\n"
                f"RSI: {result['rsi']:.2f}"
            )

        elif signal == "PUT":
            text = (
                "🔴 PUT / AŞAĞI\n\n"
                f"📊 {asset}\n"
                f"⏱ {timeframe}\n"
                f"💰 Qiymət: {result['price']}\n"
                f"📈 CALL balı: {result['call_score']}\n"
                f"📉 PUT balı: {result['put_score']}\n"
                f"RSI: {result['rsi']:.2f}"
            )

        else:
            text = (
                "🟡 WAIT / GÖZLƏ\n\n"
                f"📊 {asset}\n"
                f"⏱ {timeframe}\n"
                f"💰 Qiymət: {result['price']}\n"
                f"📈 CALL balı: {result['call_score']}\n"
                f"📉 PUT balı: {result['put_score']}\n"
                f"RSI: {result['rsi']:.2f}"
            )

        await query.message.reply_photo(
            photo=InputFile(
                image,
                filename="signal.png"
            ),
            caption=text,
            reply_markup=after_signal_menu()
        )

    except Exception as e:

        await query.message.reply_text(
            "❌ Analiz zamanı xəta baş verdi.\n\n"
            f"{str(e)}",
            reply_markup=after_signal_menu()
        )


# =========================
# START
# =========================

async def start(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    user_id = update.effective_user.id

    settings = get_settings(user_id)

    await update.message.reply_text(
        "🤖 POCKET OPTION SİQNAL BOTU\n\n"
        "📊 Aktiv seç:\n"
        f"{settings['asset']}\n\n"
        "⏱ Müddət:\n"
        f"{settings['timeframe']}\n\n"
        "Aşağıdakı düymələrdən istifadə et.",
        reply_markup=main_menu()
    )


# =========================
# CALLBACK
# =========================

async def callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query

    await query.answer()

    user_id = query.from_user.id

    settings = get_settings(user_id)

    data = query.data

    # -------------------------
    # ASSET MENU
    # -------------------------

    if data == "asset_menu":

        await query.edit_message_text(
            "📊 AKTİVİ SEÇ:",
            reply_markup=asset_menu()
        )

        return

    # -------------------------
    # TIME MENU
    # -------------------------

    if data == "time_menu":

        await query.edit_message_text(
            "⏱ MÜDDƏTİ SEÇ:",
            reply_markup=time_menu()
        )

        return

    # -------------------------
    # ASSET SELECT
    # -------------------------

    if data.startswith("asset:"):

        asset = data.split(
            ":",
            1
        )[1]

        settings["asset"] = asset

        await query.edit_message_text(
            f"✅ Aktiv seçildi:\n\n"
            f"📊 {asset}\n\n"
            f"⏱ Müddət: {settings['timeframe']}\n\n"
            f"İndi siqnal ala bilərsən.",
            reply_markup=main_menu()
        )

        return

    # -------------------------
    # TIME SELECT
    # -------------------------

    if data.startswith("time:"):

        timeframe = data.split(
            ":",
            1
        )[1]

        settings["timeframe"] = timeframe

        await query.edit_message_text(
            f"✅ Müddət seçildi:\n\n"
            f"⏱ {timeframe}\n\n"
            f"📊 Aktiv: {settings['asset']}\n\n"
            f"İndi siqnal ala bilərsən.",
            reply_markup=main_menu()
        )

        return

    # -------------------------
    # BACK
    # -------------------------

    if data == "back":

        await query.edit_message_text(
            "🤖 POCKET OPTION SİQNAL BOTU\n\n"
            f"📊 Aktiv: {settings['asset']}\n"
            f"⏱ Müddət: {settings['timeframe']}\n\n"
            "Seçimini et:",
            reply_markup=main_menu()
        )

        return

    # -------------------------
    # NEW SIGNAL
    # -------------------------
    # ƏSAS DƏYİŞİKLİK BURADADIR.
    # Artıq menyu göstərmir.
    # Birbaşa yeni analiz edir.

    if data == "new_signal":

        await send_signal_result(
            query,
            settings
        )

        return

    # -------------------------
    # SIGNAL
    # -------------------------

    if data == "signal":

        await send_signal_result(
            query,
            settings
        )

        return


# =========================
# STATUS
# =========================

async def status_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    user_id = update.effective_user.id

    settings = get_settings(user_id)

    await update.message.reply_text(
        "📌 AKTİV SEÇİMLƏRİN\n\n"
        f"📊 Aktiv: {settings['asset']}\n"
        f"⏱ Müddət: {settings['timeframe']}"
    )


# =========================
# MAIN
# =========================

def main():

    if not TELEGRAM_TOKEN:
        raise Exception(
            "TELEGRAM_TOKEN tapılmadı."
        )

    if not TWELVE_DATA_KEY:
        raise Exception(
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
        "🤖 Telegram Signal Bot başladı..."
    )

    app.run_polling()


if __name__ == "__main__":
    main()
