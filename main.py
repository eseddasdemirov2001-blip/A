import os
import io
import time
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

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
TWELVE_DATA_KEY = os.getenv("TWELVE_DATA_KEY")

user_settings = {}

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
            "timeframe": "1min"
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
        ]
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
            )
        ]
    ])


def asset_menu():

    buttons = []

    for asset in ASSETS:

        buttons.append([
            InlineKeyboardButton(
                asset,
                callback_data=f"asset:{asset}"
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
                "⚡ 5 saniyə",
                callback_data="time:5s"
            )
        ],
        [
            InlineKeyboardButton(
                "⚡ 15 saniyə",
                callback_data="time:15s"
            )
        ],
        [
            InlineKeyboardButton(
                "⚡ 30 saniyə",
                callback_data="time:30s"
            )
        ],
        [
            InlineKeyboardButton(
                "⏱ 1 dəqiqə",
                callback_data="time:1min"
            )
        ],
        [
            InlineKeyboardButton(
                "⏱ 5 dəqiqə",
                callback_data="time:5min"
            )
        ],
        [
            InlineKeyboardButton(
                "⏱ 15 dəqiqə",
                callback_data="time:15min"
            )
        ],
        [
            InlineKeyboardButton(
                "⏱ 30 dəqiqə",
                callback_data="time:30min"
            )
        ],
        [
            InlineKeyboardButton(
                "⬅️ GERİ",
                callback_data="back"
            )
        ]
    ])


# =========================
# TWELVE DATA
# =========================

def get_data(asset, timeframe):

    url = "https://api.twelvedata.com/time_series"

    params = {
        "symbol": asset,
        "interval": timeframe,
        "outputsize": 150,
        "apikey": TWELVE_DATA_KEY,
        "format": "JSON"
    }

    response = requests.get(
        url,
        params=params,
        timeout=20
    )

    data = response.json()

    if "values" not in data:

        raise Exception(
            data.get(
                "message",
                "Bazar məlumatı alınmadı."
            )
        )

    df = pd.DataFrame(
        data["values"]
    )

    for col in [
        "open",
        "high",
        "low",
        "close"
    ]:

        df[col] = pd.to_numeric(
            df[col],
            errors="coerce"
        )

    df = df.sort_values(
        "datetime"
    )

    df = df.dropna()

    df = df.reset_index(
        drop=True
    )

    return df


# =========================
# REAL TIME PRICE
# =========================

def get_price(asset):

    url = "https://api.twelvedata.com/price"

    params = {
        "symbol": asset,
        "apikey": TWELVE_DATA_KEY
    }

    response = requests.get(
        url,
        params=params,
        timeout=10
    )

    data = response.json()

    if "price" not in data:

        raise Exception(
            data.get(
                "message",
                "Qiymət alınmadı."
            )
        )

    return float(
        data["price"]
    )


# =========================
# SHORT SIGNAL
# =========================

def short_signal(
    asset,
    seconds
):

    prices = []

    # başlanğıc qiymət
    first = get_price(
        asset
    )

    prices.append(first)

    # qiymətləri toplayırıq
    # hər 2 saniyədən bir
    # maksimum 15 saniyəlik pəncərə
    samples = max(
        3,
        seconds // 2
    )

    for _ in range(samples - 1):

        time.sleep(2)

        try:

            price = get_price(
                asset
            )

            prices.append(
                price
            )

        except Exception:
            pass

    if len(prices) < 2:

        raise Exception(
            "Qısa müddətli qiymət məlumatı alınmadı."
        )

    first_price = prices[0]
    last_price = prices[-1]

    movement = (
        last_price -
        first_price
    )

    # momentum
    positive = 0
    negative = 0

    for i in range(
        1,
        len(prices)
    ):

        if prices[i] > prices[i - 1]:
            positive += 1

        elif prices[i] < prices[i - 1]:
            negative += 1

    call_score = 0
    put_score = 0

    if movement > 0:
        call_score += 50
    else:
        put_score += 50

    if positive > negative:
        call_score += 30
    else:
        put_score += 30

    if last_price > first_price:
        call_score += 20
    else:
        put_score += 20

    if call_score >= put_score:
        signal = "CALL"
    else:
        signal = "PUT"

    return {
        "signal": signal,
        "price": last_price,
        "call": call_score,
        "put": put_score
    }


# =========================
# INDICATORS
# =========================

def indicators(df):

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

    df["ema200"] = df["close"].ewm(
        span=200,
        adjust=False
    ).mean()

    delta = df["close"].diff()

    gain = delta.where(
        delta > 0,
        0
    )

    loss = -delta.where(
        delta < 0,
        0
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

    df["rsi"] = 100 - (
        100 / (1 + rs)
    )

    ema12 = df["close"].ewm(
        span=12,
        adjust=False
    ).mean()

    ema26 = df["close"].ewm(
        span=26,
        adjust=False
    ).mean()

    df["macd"] = (
        ema12 -
        ema26
    )

    df["macd_signal"] = df[
        "macd"
    ].ewm(
        span=9,
        adjust=False
    ).mean()

    df["hist"] = (
        df["macd"] -
        df["macd_signal"]
    )

    return df


# =========================
# NORMAL SIGNAL
# =========================

def normal_signal(
    asset,
    timeframe
):

    df = get_data(
        asset,
        timeframe
    )

    df = indicators(
        df
    )

    last = df.iloc[-1]
    prev = df.iloc[-2]

    call = 0
    put = 0

    if last["ema9"] > last["ema21"]:
        call += 20
    else:
        put += 20

    if last["ema21"] > last["ema50"]:
        call += 15
    else:
        put += 15

    if last["ema50"] > last["ema200"]:
        call += 15
    else:
        put += 15

    if last["close"] > last["ema21"]:
        call += 15
    else:
        put += 15

    if last["rsi"] > 50:
        call += 15
    else:
        put += 15

    if last["macd"] > last["macd_signal"]:
        call += 15
    else:
        put += 15

    if last["hist"] > prev["hist"]:
        call += 10
    else:
        put += 10

    if last["close"] > last["open"]:
        call += 10
    else:
        put += 10

    recent = df.iloc[-3:]

    bullish = (
        recent["close"] >
        recent["open"]
    ).sum()

    bearish = (
        recent["close"] <
        recent["open"]
    ).sum()

    if bullish >= 2:
        call += 10

    if bearish >= 2:
        put += 10

    if call >= put:
        signal = "CALL"
    else:
        signal = "PUT"

    return {
        "signal": signal,
        "price": float(
            last["close"]
        ),
        "call": call,
        "put": put
    }


# =========================
# ANALYZE
# =========================

def analyze(
    asset,
    timeframe
):

    if timeframe in [
        "5s",
        "15s",
        "30s"
    ]:

        seconds = int(
            timeframe.replace(
                "s",
                ""
            )
        )

        return short_signal(
            asset,
            seconds
        )

    return normal_signal(
        asset,
        timeframe
    )


# =========================
# PNG
# =========================

def create_png(
    asset,
    timeframe,
    result
):

    signal = result["signal"]

    fig, ax = plt.subplots(
        figsize=(8, 4.5)
    )

    fig.patch.set_facecolor(
        "#111111"
    )

    ax.set_facecolor(
        "#111111"
    )

    ax.axis("off")

    ax.text(
        0.5,
        0.88,
        "POCKET OPTION",
        ha="center",
        va="center",
        fontsize=23,
        color="white",
        fontweight="bold",
        transform=ax.transAxes
    )

    ax.text(
        0.5,
        0.73,
        f"{asset}  •  {timeframe}",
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
            fontsize=105,
            color="green",
            fontweight="bold",
            transform=ax.transAxes
        )

        ax.text(
            0.5,
            0.16,
            "CALL / YUXARI",
            ha="center",
            va="center",
            fontsize=23,
            color="green",
            fontweight="bold",
            transform=ax.transAxes
        )

    else:

        ax.text(
            0.5,
            0.45,
            "↓",
            ha="center",
            va="center",
            fontsize=105,
            color="red",
            fontweight="bold",
            transform=ax.transAxes
        )

        ax.text(
            0.5,
            0.16,
            "PUT / AŞAĞI",
            ha="center",
            va="center",
            fontsize=23,
            color="red",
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
# SEND SIGNAL
# =========================

async def send_signal(
    query,
    settings
):

    asset = settings["asset"]
    timeframe = settings["timeframe"]

    try:

        await query.edit_message_text(
            "🔎 ANALİZ EDİLİR...\n\n"
            f"📊 {asset}\n"
            f"⏱ {timeframe}\n\n"
            "⏳"
        )

        result = analyze(
            asset,
            timeframe
        )

        image = create_png(
            asset,
            timeframe,
            result
        )

        if result["signal"] == "CALL":

            caption = (
                "🟢 CALL / YUXARI\n\n"
                f"📊 Aktiv: {asset}\n"
                f"⏱ Müddət: {timeframe}\n"
                f"💰 Qiymət: {result['price']}\n\n"
                f"📈 CALL: {result['call']}\n"
                f"📉 PUT: {result['put']}"
            )

        else:

            caption = (
                "🔴 PUT / AŞAĞI\n\n"
                f"📊 Aktiv: {asset}\n"
                f"⏱ Müddət: {timeframe}\n"
                f"💰 Qiymət: {result['price']}\n\n"
                f"📈 CALL: {result['call']}\n"
                f"📉 PUT: {result['put']}"
            )

        await query.message.reply_photo(
            photo=InputFile(
                image,
                filename="signal.png"
            ),
            caption=caption,
            reply_markup=after_signal_menu()
        )

    except Exception as e:

        await query.message.reply_text(
            "❌ Analiz zamanı xəta:\n\n"
            + str(e),
            reply_markup=after_signal_menu()
        )


# =========================
# START
# =========================

async def start(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    settings = get_settings(
        update.effective_user.id
    )

    await update.message.reply_text(
        "🤖 POCKET OPTION SİQNAL BOTU\n\n"
        f"📊 Aktiv: {settings['asset']}\n"
        f"⏱ Müddət: {settings['timeframe']}\n\n"
        "Seçimini et:",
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

    settings = get_settings(
        query.from_user.id
    )

    data = query.data

    if data == "asset_menu":

        await query.edit_message_text(
            "📊 AKTİVİ SEÇ:",
            reply_markup=asset_menu()
        )

        return

    if data == "time_menu":

        await query.edit_message_text(
            "⏱ MÜDDƏTİ SEÇ:",
            reply_markup=time_menu()
        )

        return

    if data.startswith("asset:"):

        settings["asset"] = data.split(
            ":",
            1
        )[1]

        await query.edit_message_text(
            "✅ AKTİV SEÇİLDİ\n\n"
            f"📊 {settings['asset']}\n"
            f"⏱ {settings['timeframe']}",
            reply_markup=main_menu()
        )

        return

    if data.startswith("time:"):

        settings["timeframe"] = data.split(
            ":",
            1
        )[1]

        await query.edit_message_text(
            "✅ MÜDDƏT SEÇİLDİ\n\n"
            f"📊 {settings['asset']}\n"
            f"⏱ {settings['timeframe']}",
            reply_markup=main_menu()
        )

        return

    if data == "back":

        await query.edit_message_text(
            "🤖 POCKET OPTION SİQNAL BOTU\n\n"
            f"📊 Aktiv: {settings['asset']}\n"
            f"⏱ Müddət: {settings['timeframe']}",
            reply_markup=main_menu()
        )

        return

    if data == "signal":

        await send_signal(
            query,
            settings
        )

        return

    if data == "new_signal":

        await send_signal(
            query,
            settings
        )

        return


# =========================
# MAIN
# =========================

def main():

    if not TELEGRAM_TOKEN:
        raise Exception(
            "TELEGRAM_TOKEN yoxdur."
        )

    if not TWELVE_DATA_KEY:
        raise Exception(
            "TWELVE_DATA_KEY yoxdur."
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
        CallbackQueryHandler(
            callback
        )
    )

    print(
        "BOT ISLEYIR..."
    )

    app.run_polling()


if __name__ == "__main__":
    main()
