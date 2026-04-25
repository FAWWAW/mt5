"""
╔══════════════════════════════════════════════════════════════╗
║        MT5 TELEGRAM AUTO TRADING BOT  —  Python Edition     ║
║        Basis: MetaTrader5 Official Python Library            ║
║        by: @yourbot                                          ║
╚══════════════════════════════════════════════════════════════╝

SYARAT:
  - Windows 10/11 (MetaTrader5 lib hanya support Windows)
  - MetaTrader 5 terminal sudah terinstall & login
  - Python 3.10+
  - pip install -r requirements.txt

CARA PAKAI:
  1. Isi bagian CONFIG di bawah
  2. Pastikan MT5 terminal sudah terbuka & login
  3. python bot.py
"""

# ═══════════════════════════════════════════════════════════════
#  KONFIGURASI  ← edit bagian ini
# ═══════════════════════════════════════════════════════════════
CONFIG = {

    # ── Telegram ──────────────────────────────────────────────
    "TELEGRAM_TOKEN" : "ISI_TOKEN_BOT_TELEGRAM",   # dari @BotFather
    "ADMIN_ID"       : 123456789,                   # Telegram user ID kamu

    # ── MetaTrader 5 ──────────────────────────────────────────
    # Kosongkan path jika MT5 sudah ada di default location
    "MT5_PATH"       : r"C:\Program Files\MetaTrader 5\terminal64.exe",
    "MT5_LOGIN"      : 5049707757,                  # nomor akun
    "MT5_PASSWORD"   : "!wUdPr8m",                  # password
    "MT5_SERVER"     : "MetaQuotes-Demo",           # nama server

    # ── Default trading ───────────────────────────────────────
    "SYMBOL"         : "EURUSD",
    "LOT"            : 0.01,
    "TP_PIPS"        : 50,
    "SL_PIPS"        : 30,
    "STRATEGY"       : "EMA_CROSS",   # EMA_CROSS | RSI | MACD | BOLLINGER | SCALPING
    "MAX_TRADES"     : 3,
    "MAX_DAILY_LOSS" : 5.0,           # persen dari balance
    "MAGIC"          : 73641,         # magic number unik bot ini

    # ── Auto trading ──────────────────────────────────────────
    "SCAN_INTERVAL"  : 1,             # detik — cek sinyal setiap N detik
    "PNL_NOTIF_SEC"  : 5,             # detik — kirim notif profit/loss

    # ── Backtest ──────────────────────────────────────────────
    "BT_DAYS"        : 30,
    "BT_TF"          : "H1",
    "BT_BALANCE"     : 10000.0,
    "BT_COMMISSION"  : 7.0,          # USD per lot roundturn
    "BT_SPREAD"      : 1.0,          # pips

    # ── Grid ──────────────────────────────────────────────────
    "GRID_STEP_PIPS" : 20,
    "GRID_LEVELS"    : 5,
    "GRID_TP_PIPS"   : 20,
    "GRID_LOT"       : 0.01,

    # ── DCA ───────────────────────────────────────────────────
    "DCA_INIT_LOT"   : 0.01,
    "DCA_MULTIPLIER" : 1.5,
    "DCA_STEP_PIPS"  : 30,
    "DCA_MAX_ORDERS" : 5,
    "DCA_TP_PIPS"    : 20,

    # ── Logging ───────────────────────────────────────────────
    "LOG_FILE"       : "bot.log",
}

# ═══════════════════════════════════════════════════════════════
#  IMPORTS
# ═══════════════════════════════════════════════════════════════
import asyncio
import json
import logging
import math
import os
import sys
import threading
import time
from datetime import datetime, timedelta
from typing import Optional

import numpy as np
import pandas as pd

try:
    import MetaTrader5 as mt5
except ImportError:
    print("ERROR: pip install MetaTrader5")
    print("CATATAN: Library ini hanya berjalan di Windows!")
    sys.exit(1)

try:
    import ta
except ImportError:
    print("ERROR: pip install ta")
    sys.exit(1)

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
    MessageHandler,
    filters,
)
from telegram.constants import ParseMode

# ═══════════════════════════════════════════════════════════════
#  LOGGER
# ═══════════════════════════════════════════════════════════════
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(levelname)s: %(message)s",
    datefmt="%H:%M:%S",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(CONFIG["LOG_FILE"], encoding="utf-8"),
    ],
)
log = logging.getLogger(__name__)

# ═══════════════════════════════════════════════════════════════
#  DATABASE  (JSON file sederhana, tanpa dependensi tambahan)
# ═══════════════════════════════════════════════════════════════
DB_FILE = "data.json"

def _db_load():
    if not os.path.exists(DB_FILE):
        return {"settings": {}, "trades": [], "grid": {}, "dca": {}}
    with open(DB_FILE, "r") as f:
        return json.load(f)

def _db_save(data):
    with open(DB_FILE, "w") as f:
        json.dump(data, f, indent=2, default=str)

def db_get_settings(uid: int) -> dict:
    data = _db_load()
    default = {
        "symbol"    : CONFIG["SYMBOL"],
        "lot"       : CONFIG["LOT"],
        "tp"        : CONFIG["TP_PIPS"],
        "sl"        : CONFIG["SL_PIPS"],
        "strategy"  : CONFIG["STRATEGY"],
        "max_trades": CONFIG["MAX_TRADES"],
        "max_loss"  : CONFIG["MAX_DAILY_LOSS"],
        "auto"      : False,
        "trailing"  : False,
        "trail_pips": 20,
        "atr_sl_tp" : True,
        "atr_mult_sl": 1.5,
        "atr_mult_tp": 2.0,
    }
    saved = data["settings"].get(str(uid), {})
    return {**default, **saved}

def db_set_settings(uid: int, patch: dict):
    data = _db_load()
    cur  = db_get_settings(uid)
    data["settings"][str(uid)] = {**cur, **patch}
    _db_save(data)

def db_add_trade(uid: int, trade: dict):
    data = _db_load()
    trade["uid"]  = uid
    trade["time"] = datetime.now().isoformat()
    data["trades"].append(trade)
    if len(data["trades"]) > 500:
        data["trades"] = data["trades"][-500:]
    _db_save(data)

def db_get_trades(uid: int, n: int = 10) -> list:
    data = _db_load()
    return [t for t in data["trades"] if t.get("uid") == uid][-n:]

def db_set_grid(uid: int, d: Optional[dict]):
    data = _db_load()
    if d is None:
        data["grid"].pop(str(uid), None)
    else:
        data["grid"][str(uid)] = d
    _db_save(data)

def db_get_grid(uid: int) -> Optional[dict]:
    return _db_load()["grid"].get(str(uid))

def db_set_dca(uid: int, d: Optional[dict]):
    data = _db_load()
    if d is None:
        data["dca"].pop(str(uid), None)
    else:
        data["dca"][str(uid)] = d
    _db_save(data)

def db_get_dca(uid: int) -> Optional[dict]:
    return _db_load()["dca"].get(str(uid))

# ═══════════════════════════════════════════════════════════════
#  MT5 MANAGER  — Official MetaTrader5 Python Library
# ═══════════════════════════════════════════════════════════════

# MT5 Timeframe mapping
TF_MAP = {
    "M1" : mt5.TIMEFRAME_M1,
    "M5" : mt5.TIMEFRAME_M5,
    "M15": mt5.TIMEFRAME_M15,
    "M30": mt5.TIMEFRAME_M30,
    "H1" : mt5.TIMEFRAME_H1,
    "H4" : mt5.TIMEFRAME_H4,
    "D1" : mt5.TIMEFRAME_D1,
}

_mt5_lock = threading.Lock()

def mt5_init() -> bool:
    """Initialize & login MT5 terminal."""
    with _mt5_lock:
        path = CONFIG.get("MT5_PATH") or None
        kwargs = {"path": path} if path else {}

        if not mt5.initialize(**kwargs):
            log.error(f"MT5 initialize failed: {mt5.last_error()}")
            return False

        login    = CONFIG["MT5_LOGIN"]
        password = CONFIG["MT5_PASSWORD"]
        server   = CONFIG["MT5_SERVER"]

        if login and password and server:
            ok = mt5.login(login=int(login), password=str(password), server=str(server))
            if not ok:
                log.error(f"MT5 login failed: {mt5.last_error()}")
                return False

        info = mt5.account_info()
        if info is None:
            log.error("MT5: no account info after login")
            return False

        log.info(f"✅ MT5 connected: {info.login} @ {info.server} | Balance: {info.balance} {info.currency}")
        return True

def mt5_shutdown():
    mt5.shutdown()

def mt5_account_info() -> dict:
    info = mt5.account_info()
    if info is None:
        raise RuntimeError(f"MT5 account_info error: {mt5.last_error()}")
    return {
        "login"      : info.login,
        "server"     : info.server,
        "balance"    : info.balance,
        "equity"     : info.equity,
        "margin"     : info.margin,
        "free_margin": info.margin_free,
        "profit"     : info.profit,
        "margin_lvl" : info.margin_level,
        "currency"   : info.currency,
        "leverage"   : info.leverage,
        "name"       : info.name,
    }

def mt5_positions(symbol: str = None, magic: int = None) -> list:
    if symbol:
        pos = mt5.positions_get(symbol=symbol)
    else:
        pos = mt5.positions_get()
    if pos is None:
        return []
    result = list(pos)
    if magic:
        result = [p for p in result if p.magic == magic]
    return result

def mt5_symbol_info(symbol: str):
    info = mt5.symbol_info(symbol)
    if info is None:
        raise RuntimeError(f"Symbol {symbol} not found")
    if not info.visible:
        mt5.symbol_select(symbol, True)
    return info

def mt5_price(symbol: str) -> dict:
    tick = mt5.symbol_info_tick(symbol)
    if tick is None:
        raise RuntimeError(f"No tick for {symbol}: {mt5.last_error()}")
    return {"bid": tick.bid, "ask": tick.ask, "time": tick.time}

def mt5_place_order(
    symbol: str,
    order_type: str,    # "BUY" | "SELL"
    lot: float,
    sl: float = 0.0,
    tp: float = 0.0,
    comment: str = "TGBot",
    magic: int = None,
) -> dict:
    """Place a market order using official MT5 API."""
    magic = magic or CONFIG["MAGIC"]
    sym   = mt5_symbol_info(symbol)

    otype = mt5.ORDER_TYPE_BUY if order_type == "BUY" else mt5.ORDER_TYPE_SELL
    price = mt5.symbol_info_tick(symbol).ask if order_type == "BUY" else mt5.symbol_info_tick(symbol).bid

    digits = sym.digits
    sl = round(sl, digits) if sl else 0.0
    tp = round(tp, digits) if tp else 0.0

    request = {
        "action"    : mt5.TRADE_ACTION_DEAL,
        "symbol"    : symbol,
        "volume"    : float(lot),
        "type"      : otype,
        "price"     : price,
        "sl"        : sl,
        "tp"        : tp,
        "deviation" : 20,
        "magic"     : magic,
        "comment"   : comment,
        "type_time" : mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_IOC,
    }

    start  = time.perf_counter()
    result = mt5.order_send(request)
    latency_ms = int((time.perf_counter() - start) * 1000)

    if result is None:
        raise RuntimeError(f"order_send returned None: {mt5.last_error()}")
    if result.retcode != mt5.TRADE_RETCODE_DONE:
        raise RuntimeError(
            f"Order failed [{result.retcode}]: {result.comment}\n"
            f"Kode: {mt5.last_error()}"
        )

    log.info(
        f"[ORDER] {order_type} {lot} {symbol} | "
        f"ticket:{result.order} sl:{sl} tp:{tp} | {latency_ms}ms"
    )
    return {"ticket": result.order, "price": result.price, "latency_ms": latency_ms}

def mt5_close_position(ticket: int) -> bool:
    """Close a position by ticket."""
    pos = mt5.positions_get(ticket=ticket)
    if not pos:
        raise RuntimeError(f"Position {ticket} not found")
    p = pos[0]

    otype = mt5.ORDER_TYPE_SELL if p.type == mt5.POSITION_TYPE_BUY else mt5.ORDER_TYPE_BUY
    price = mt5.symbol_info_tick(p.symbol).bid if p.type == mt5.POSITION_TYPE_BUY else mt5.symbol_info_tick(p.symbol).ask

    request = {
        "action"    : mt5.TRADE_ACTION_DEAL,
        "symbol"    : p.symbol,
        "volume"    : p.volume,
        "type"      : otype,
        "position"  : ticket,
        "price"     : price,
        "deviation" : 20,
        "magic"     : p.magic,
        "comment"   : "TGBot_Close",
        "type_time" : mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_IOC,
    }
    result = mt5.order_send(request)
    if result is None or result.retcode != mt5.TRADE_RETCODE_DONE:
        raise RuntimeError(f"Close failed [{result.retcode if result else 'None'}]: {result.comment if result else mt5.last_error()}")
    log.info(f"[CLOSE] Ticket {ticket} closed")
    return True

def mt5_close_all(magic: int = None) -> tuple:
    """Close all open positions (optionally filtered by magic)."""
    positions = mt5_positions(magic=magic)
    ok, fail = 0, 0
    for p in positions:
        try:
            mt5_close_position(p.ticket)
            ok += 1
        except Exception as e:
            log.error(f"Close {p.ticket} failed: {e}")
            fail += 1
    return ok, fail

def mt5_candles(symbol: str, timeframe: str = "H1", count: int = 200) -> Optional[pd.DataFrame]:
    """Get OHLCV candles as DataFrame."""
    tf = TF_MAP.get(timeframe, mt5.TIMEFRAME_H1)
    rates = mt5.copy_rates_from_pos(symbol, tf, 0, count)
    if rates is None or len(rates) == 0:
        log.warning(f"No candles for {symbol}/{timeframe}: {mt5.last_error()}")
        return None
    df = pd.DataFrame(rates)
    df["time"] = pd.to_datetime(df["time"], unit="s")
    df.rename(columns={"tick_volume": "volume"}, inplace=True)
    return df

def calc_sl_tp(
    price: float,
    order_type: str,
    atr: float,
    settings: dict,
    digits: int = 5,
) -> tuple:
    """Calculate SL and TP prices."""
    pip = 10 ** (-digits + 1) if digits >= 4 else 0.01
    sl_p = settings["sl"]  * pip
    tp_p = settings["tp"]  * pip

    if settings.get("atr_sl_tp") and atr:
        sl_use = max(sl_p, atr * settings.get("atr_mult_sl", 1.5))
        tp_use = max(tp_p, atr * settings.get("atr_mult_tp", 2.0))
    else:
        sl_use, tp_use = sl_p, tp_p

    if order_type == "BUY":
        sl = round(price - sl_use, digits)
        tp = round(price + tp_use, digits)
    else:
        sl = round(price + sl_use, digits)
        tp = round(price - tp_use, digits)
    return sl, tp

# ═══════════════════════════════════════════════════════════════
#  STRATEGIES  — Technical Analysis via `ta` library + pandas
# ═══════════════════════════════════════════════════════════════
STRATEGY_NAMES = {
    "EMA_CROSS" : "EMA Cross (9/21) + RSI",
    "RSI"       : "RSI Reversal (14)",
    "MACD"      : "MACD Signal Cross",
    "BOLLINGER" : "Bollinger Bands (20,2)",
    "SCALPING"  : "Stochastic Scalping (5,3)",
}

def _add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    c = df["close"]
    h = df["high"]
    l = df["low"]
    v = df["volume"].astype(float)

    # Trend
    df["ema9"]   = ta.trend.ema_indicator(c, window=9)
    df["ema21"]  = ta.trend.ema_indicator(c, window=21)
    df["ema50"]  = ta.trend.ema_indicator(c, window=50)
    df["sma200"] = ta.trend.sma_indicator(c, window=200)

    # Momentum
    df["rsi"]  = ta.momentum.rsi(c, window=14)
    macd_obj   = ta.trend.MACD(c, window_fast=12, window_slow=26, window_sign=9)
    df["macd"] = macd_obj.macd()
    df["macd_signal"] = macd_obj.macd_signal()
    df["macd_hist"]   = macd_obj.macd_diff()

    # Volatility
    bb   = ta.volatility.BollingerBands(c, window=20, window_dev=2)
    df["bb_upper"] = bb.bollinger_hband()
    df["bb_lower"] = bb.bollinger_lband()
    df["bb_mid"]   = bb.bollinger_mavg()
    df["atr"]      = ta.volatility.average_true_range(h, l, c, window=14)

    # Stochastic
    stoch = ta.momentum.StochasticOscillator(h, l, c, window=5, smooth_window=3)
    df["stoch_k"] = stoch.stoch()
    df["stoch_d"] = stoch.stoch_signal()

    # Volume ratio
    df["vol_ma"]  = ta.trend.sma_indicator(v, window=20)
    df["vol_ratio"] = v / df["vol_ma"].replace(0, 1)

    # Overall trend
    df["trend"] = np.where(df["ema50"] > df["sma200"], "BULL", "BEAR")

    return df

def _run_ema_cross(df: pd.DataFrame) -> Optional[dict]:
    r = df.iloc[-1]
    p = df.iloc[-2]
    cross_up   = p["ema9"] <= p["ema21"] and r["ema9"] > r["ema21"] and r["rsi"] < 70
    cross_down = p["ema9"] >= p["ema21"] and r["ema9"] < r["ema21"] and r["rsi"] > 30
    if cross_up:
        return {"signal": "BUY",  "reason": f"EMA9 cross above EMA21 | RSI {r['rsi']:.1f}",
                "atr": r["atr"], "strength": "STRONG" if r["rsi"] < 55 else "MODERATE"}
    if cross_down:
        return {"signal": "SELL", "reason": f"EMA9 cross below EMA21 | RSI {r['rsi']:.1f}",
                "atr": r["atr"], "strength": "STRONG" if r["rsi"] > 45 else "MODERATE"}
    return None

def _run_rsi(df: pd.DataFrame) -> Optional[dict]:
    r = df.iloc[-1]
    p = df.iloc[-2]
    if p["rsi"] < 30 and r["rsi"] >= 30:
        return {"signal": "BUY",  "reason": f"RSI oversold reversal ({p['rsi']:.1f}→{r['rsi']:.1f})",
                "atr": r["atr"], "strength": "STRONG"}
    if p["rsi"] > 70 and r["rsi"] <= 70:
        return {"signal": "SELL", "reason": f"RSI overbought reversal ({p['rsi']:.1f}→{r['rsi']:.1f})",
                "atr": r["atr"], "strength": "STRONG"}
    return None

def _run_macd(df: pd.DataFrame) -> Optional[dict]:
    r = df.iloc[-1]
    p = df.iloc[-2]
    cross_up   = p["macd"] < p["macd_signal"] and r["macd"] > r["macd_signal"] and r["macd_hist"] > 0
    cross_down = p["macd"] > p["macd_signal"] and r["macd"] < r["macd_signal"] and r["macd_hist"] < 0
    if cross_up:
        return {"signal": "BUY",  "reason": f"MACD cross above signal (hist +{r['macd_hist']:.5f})",
                "atr": r["atr"], "strength": "MODERATE"}
    if cross_down:
        return {"signal": "SELL", "reason": f"MACD cross below signal (hist {r['macd_hist']:.5f})",
                "atr": r["atr"], "strength": "MODERATE"}
    return None

def _run_bollinger(df: pd.DataFrame) -> Optional[dict]:
    r = df.iloc[-1]
    if r["close"] <= r["bb_lower"] and r["rsi"] < 40:
        return {"signal": "BUY",  "reason": f"Price at lower BB | RSI {r['rsi']:.1f}",
                "atr": r["atr"], "strength": "STRONG" if r["rsi"] < 30 else "MODERATE"}
    if r["close"] >= r["bb_upper"] and r["rsi"] > 60:
        return {"signal": "SELL", "reason": f"Price at upper BB | RSI {r['rsi']:.1f}",
                "atr": r["atr"], "strength": "STRONG" if r["rsi"] > 70 else "MODERATE"}
    return None

def _run_scalping(df: pd.DataFrame) -> Optional[dict]:
    r = df.iloc[-1]
    p = df.iloc[-2]
    cross_up   = p["stoch_k"] < p["stoch_d"] and r["stoch_k"] > r["stoch_d"] and r["stoch_k"] < 80 and r["close"] > r["ema9"]
    cross_down = p["stoch_k"] > p["stoch_d"] and r["stoch_k"] < r["stoch_d"] and r["stoch_k"] > 20 and r["close"] < r["ema9"]
    if cross_up:
        return {"signal": "BUY",  "reason": f"Stoch K↑ ({r['stoch_k']:.1f}) above EMA9",
                "atr": r["atr"], "strength": "STRONG" if r["stoch_k"] < 20 else "MODERATE"}
    if cross_down:
        return {"signal": "SELL", "reason": f"Stoch K↓ ({r['stoch_k']:.1f}) below EMA9",
                "atr": r["atr"], "strength": "STRONG" if r["stoch_k"] > 80 else "MODERATE"}
    return None

_STRATEGY_FN = {
    "EMA_CROSS" : _run_ema_cross,
    "RSI"       : _run_rsi,
    "MACD"      : _run_macd,
    "BOLLINGER" : _run_bollinger,
    "SCALPING"  : _run_scalping,
}

def run_strategy(name: str, df: pd.DataFrame) -> Optional[dict]:
    if df is None or len(df) < 60:
        return None
    df = _add_indicators(df.copy())
    fn = _STRATEGY_FN.get(name, _run_ema_cross)
    result = fn(df)
    if result:
        r = df.iloc[-1]
        result["trend"]     = str(r.get("trend", "NEUTRAL"))
        result["vol_ratio"] = round(float(r.get("vol_ratio", 1.0)), 2)
        result["confirmed"] = (
            (result["signal"] == "BUY"  and result["trend"] == "BULL") or
            (result["signal"] == "SELL" and result["trend"] == "BEAR")
        )
    return result

def market_summary(df: pd.DataFrame) -> Optional[dict]:
    if df is None or len(df) < 30:
        return None
    df = _add_indicators(df.copy())
    r  = df.iloc[-1]
    bb_pos = "MIDDLE"
    if r["close"] >= r["bb_upper"]: bb_pos = "UPPER"
    elif r["close"] <= r["bb_lower"]: bb_pos = "LOWER"
    return {
        "price"    : r["close"],
        "trend"    : r.get("trend", "–"),
        "rsi"      : round(r["rsi"], 1),
        "macd_hist": round(r["macd_hist"], 5),
        "bb_pos"   : bb_pos,
        "atr"      : round(r["atr"], 5),
        "ema9"     : round(r["ema9"], 5),
        "ema21"    : round(r["ema21"], 5),
        "vol_ratio": round(r["vol_ratio"], 2),
    }

# ═══════════════════════════════════════════════════════════════
#  BACKTESTING ENGINE
# ═══════════════════════════════════════════════════════════════
def run_backtest(
    symbol: str,
    strategy: str,
    tf: str     = None,
    days: int   = None,
    lot: float  = None,
    tp_pips: int = None,
    sl_pips: int = None,
    balance: float = None,
) -> dict:
    tf       = tf      or CONFIG["BT_TF"]
    days     = days    or CONFIG["BT_DAYS"]
    lot      = lot     or CONFIG["BT_BALANCE"] and CONFIG["LOT"]
    tp_pips  = tp_pips or CONFIG["TP_PIPS"]
    sl_pips  = sl_pips or CONFIG["SL_PIPS"]
    balance  = balance or CONFIG["BT_BALANCE"]
    comm     = CONFIG["BT_COMMISSION"]
    spread   = CONFIG["BT_SPREAD"]

    # Candle count estimation
    bars_per_day = {"M1": 1440, "M5": 288, "M15": 96, "M30": 48,
                    "H1": 24, "H4": 6, "D1": 1}.get(tf, 24)
    count = days * bars_per_day + 250  # extra for indicators

    df = mt5_candles(symbol, tf, count)
    if df is None or len(df) < 60:
        raise RuntimeError(f"Data tidak cukup untuk backtest {symbol}/{tf}")

    df = _add_indicators(df.copy())
    fn = _STRATEGY_FN.get(strategy, _run_ema_cross)

    pip      = 0.0001
    cur_bal  = balance
    trades   = []
    open_t   = None

    for i in range(60, len(df)):
        row = df.iloc[i]

        # Check existing open trade
        if open_t:
            hi, lo = row["high"], row["low"]
            if open_t["type"] == "BUY":
                if lo <= open_t["sl"]:
                    pnl = (open_t["sl"] - open_t["entry"]) / pip * pip * 10 * lot - comm * lot
                    cur_bal += pnl
                    trades.append({**open_t, "exit": open_t["sl"], "result": "SL", "pnl": round(pnl, 2)})
                    open_t = None
                elif hi >= open_t["tp"]:
                    pnl = (open_t["tp"] - open_t["entry"]) / pip * pip * 10 * lot - comm * lot
                    cur_bal += pnl
                    trades.append({**open_t, "exit": open_t["tp"], "result": "TP", "pnl": round(pnl, 2)})
                    open_t = None
            else:
                if hi >= open_t["sl"]:
                    pnl = (open_t["entry"] - open_t["sl"]) / pip * pip * 10 * lot - comm * lot
                    cur_bal += pnl
                    trades.append({**open_t, "exit": open_t["sl"], "result": "SL", "pnl": round(-abs(pnl), 2)})
                    open_t = None
                elif lo <= open_t["tp"]:
                    pnl = (open_t["entry"] - open_t["tp"]) / pip * pip * 10 * lot - comm * lot
                    cur_bal += pnl
                    trades.append({**open_t, "exit": open_t["tp"], "result": "TP", "pnl": round(pnl, 2)})
                    open_t = None

        if not open_t:
            sig = fn(df.iloc[:i + 1])
            if sig:
                entry = row["close"] + (spread * pip if sig["signal"] == "BUY" else -spread * pip)
                sl_p  = sl_pips * pip
                tp_p  = tp_pips * pip
                if sig["signal"] == "BUY":
                    sl = entry - sl_p
                    tp = entry + tp_p
                else:
                    sl = entry + sl_p
                    tp = entry - tp_p
                open_t = {"type": sig["signal"], "entry": entry, "sl": sl, "tp": tp, "bar": i}

    if not trades:
        return {"total": 0, "wins": 0, "losses": 0, "win_rate": 0,
                "total_pnl": 0, "final_balance": balance, "max_dd": 0, "profit_factor": 0}

    wins   = [t for t in trades if t["result"] == "TP"]
    losses = [t for t in trades if t["result"] == "SL"]
    total_pnl = sum(t["pnl"] for t in trades)

    # Max drawdown
    peak, bal2, max_dd = balance, balance, 0
    for t in trades:
        bal2 += t["pnl"]
        if bal2 > peak: peak = bal2
        dd = peak - bal2
        if dd > max_dd: max_dd = dd

    gross_win  = sum(t["pnl"] for t in wins)
    gross_loss = abs(sum(t["pnl"] for t in losses))
    pf = round(gross_win / gross_loss, 2) if gross_loss else float("inf")

    return {
        "total"        : len(trades),
        "wins"         : len(wins),
        "losses"       : len(losses),
        "win_rate"     : round(len(wins) / len(trades) * 100, 1),
        "total_pnl"    : round(total_pnl, 2),
        "final_balance": round(cur_bal, 2),
        "max_dd"       : round(max_dd, 2),
        "profit_factor": pf,
    }

# ═══════════════════════════════════════════════════════════════
#  AUTO TRADER  (background thread, scan setiap 1 detik)
# ═══════════════════════════════════════════════════════════════
_auto_active   : dict = {}   # uid -> threading.Event (stop flag)
_last_equity   : dict = {}   # uid -> float
_notif_cb      = None        # set after bot init

def _send_notif(uid: int, msg: str):
    if _notif_cb:
        asyncio.run_coroutine_threadsafe(_notif_cb(uid, msg), _loop)

def _trading_loop(uid: int, stop_event: threading.Event):
    log.info(f"[AutoTrade] Started for uid={uid}")
    pnl_timer = time.time()

    while not stop_event.is_set():
        loop_start = time.time()
        try:
            s = db_get_settings(uid)
            if not s.get("auto"):
                break

            acc = mt5_account_info()

            # ── P/L notification every N seconds ──────────────
            now = time.time()
            if now - pnl_timer >= CONFIG["PNL_NOTIF_SEC"]:
                pnl_timer = now
                last_eq   = _last_equity.get(uid)
                cur_eq    = acc["equity"]
                if last_eq is not None and abs(cur_eq - last_eq) > 0.01:
                    arrow = "🟢" if cur_eq >= last_eq else "🔴"
                    pnl_sign = "+" if acc["profit"] >= 0 else ""
                    _send_notif(uid,
                        f"{arrow} *Update P/L*\n"
                        f"Profit: `{pnl_sign}{acc['profit']:.2f} {acc['currency']}`\n"
                        f"Equity: `{cur_eq:.2f}` | Balance: `{acc['balance']:.2f}`"
                    )
                _last_equity[uid] = cur_eq

            # ── Daily loss guard ───────────────────────────────
            init_bal = acc["balance"] - acc["profit"]
            if init_bal > 0:
                loss_pct = (init_bal - acc["balance"]) / init_bal * 100
                if loss_pct >= s["max_loss"]:
                    db_set_settings(uid, {"auto": False})
                    _send_notif(uid,
                        f"⛔ *Auto Trading Dihentikan*\n"
                        f"Limit loss harian: `{loss_pct:.2f}%` ≥ `{s['max_loss']}%`"
                    )
                    break

            # ── Max open trades guard ──────────────────────────
            my_pos = mt5_positions(magic=CONFIG["MAGIC"])
            if len(my_pos) >= s["max_trades"]:
                time.sleep(CONFIG["SCAN_INTERVAL"])
                continue

            # ── Get candles ────────────────────────────────────
            tf = "M5" if s["strategy"] == "SCALPING" else "H1"
            df = mt5_candles(s["symbol"], tf, 250)
            if df is None or len(df) < 60:
                time.sleep(CONFIG["SCAN_INTERVAL"])
                continue

            # ── Run strategy ───────────────────────────────────
            sig = run_strategy(s["strategy"], df)
            if not sig:
                time.sleep(CONFIG["SCAN_INTERVAL"])
                continue

            # ── Avoid duplicate direction ──────────────────────
            same_dir = any(
                (sig["signal"] == "BUY"  and p.type == mt5.POSITION_TYPE_BUY) or
                (sig["signal"] == "SELL" and p.type == mt5.POSITION_TYPE_SELL)
                for p in my_pos
            )
            if same_dir:
                time.sleep(CONFIG["SCAN_INTERVAL"])
                continue

            # ── Place order ────────────────────────────────────
            sym_info = mt5_symbol_info(s["symbol"])
            price_d  = mt5_price(s["symbol"])
            entry    = price_d["ask"] if sig["signal"] == "BUY" else price_d["bid"]
            sl, tp   = calc_sl_tp(entry, sig["signal"], sig.get("atr", 0), s, sym_info.digits)

            start   = time.perf_counter()
            res     = mt5_place_order(
                symbol=s["symbol"], order_type=sig["signal"],
                lot=s["lot"], sl=sl, tp=tp,
                comment=f"TGBot_{s['strategy']}", magic=CONFIG["MAGIC"]
            )
            latency = res["latency_ms"]

            db_add_trade(uid, {
                "symbol": s["symbol"], "type": sig["signal"],
                "lot": s["lot"], "entry": entry, "sl": sl, "tp": tp,
                "strategy": s["strategy"], "reason": sig["reason"],
                "ticket": res["ticket"], "latency_ms": latency,
            })

            e = "📈" if sig["signal"] == "BUY" else "📉"
            confirmed = "✅ Dikonfirmasi" if sig.get("confirmed") else "⚠️ Counter-trend"
            _send_notif(uid,
                f"{e} *Trade Otomatis Dibuka!*\n"
                f"`{s['symbol']}` | {sig['signal']} | {s['lot']} lot\n"
                f"Entry: `{entry}` | SL: `{sl}` | TP: `{tp}`\n"
                f"Strategi: `{s['strategy']}`\n"
                f"Sinyal: {sig['reason']}\n"
                f"Trend: {sig['trend']} | Vol: {sig['vol_ratio']}x\n"
                f"{confirmed} | ⚡ `{latency}ms`"
            )

        except Exception as ex:
            log.error(f"[AutoTrade] uid={uid}: {ex}")

        # Precise 1-second interval
        elapsed = time.time() - loop_start
        sleep_t = max(0, CONFIG["SCAN_INTERVAL"] - elapsed)
        stop_event.wait(sleep_t)

    log.info(f"[AutoTrade] Stopped for uid={uid}")

def start_auto(uid: int):
    stop_auto(uid)
    ev = threading.Event()
    _auto_active[uid] = ev
    t  = threading.Thread(target=_trading_loop, args=(uid, ev), daemon=True)
    t.start()

def stop_auto(uid: int):
    ev = _auto_active.pop(uid, None)
    if ev:
        ev.set()

def is_auto(uid: int) -> bool:
    return uid in _auto_active

# ═══════════════════════════════════════════════════════════════
#  GRID ENGINE
# ═══════════════════════════════════════════════════════════════
_grid_threads: dict = {}

def _grid_loop(uid: int, stop_event: threading.Event):
    sess = db_get_grid(uid)
    if not sess:
        return
    pip = 0.0001
    log.info(f"[Grid] Started uid={uid} {sess['symbol']}")

    while not stop_event.is_set():
        try:
            sess = db_get_grid(uid)
            if not sess:
                break

            cur = mt5_price(sess["symbol"])
            mid = (cur["bid"] + cur["ask"]) / 2

            for lvl in sess["levels"]:
                placed = any(p["level"] == lvl["level"] for p in sess["placed"])
                if placed:
                    continue
                if abs(mid - lvl["price"]) <= 2 * pip:
                    tp_price = (
                        round(lvl["price"] + sess["tp_pips"] * pip, 5)
                        if lvl["type"] == "BUY"
                        else round(lvl["price"] - sess["tp_pips"] * pip, 5)
                    )
                    try:
                        res = mt5_place_order(
                            symbol=sess["symbol"], order_type=lvl["type"],
                            lot=sess["lot_size"], sl=0, tp=tp_price,
                            comment=f"TGBot_Grid_L{lvl['level']}", magic=CONFIG["MAGIC"]
                        )
                        sess["placed"].append({"level": lvl["level"], "ticket": res["ticket"]})
                        db_set_grid(uid, sess)
                        e = "📈" if lvl["type"] == "BUY" else "📉"
                        _send_notif(uid,
                            f"{e} *Grid Order*\n"
                            f"Level {lvl['level']:+d} | {lvl['type']} @ `{lvl['price']}`\n"
                            f"TP: `{tp_price}`"
                        )
                    except Exception as ex:
                        log.error(f"[Grid] Place error: {ex}")
        except Exception as ex:
            log.error(f"[Grid] Loop error: {ex}")
        stop_event.wait(2)

    log.info(f"[Grid] Stopped uid={uid}")

def start_grid(uid: int, symbol: str):
    stop_grid(uid)
    pip  = 0.0001
    cur  = mt5_price(symbol)
    mid  = (cur["bid"] + cur["ask"]) / 2
    n    = CONFIG["GRID_LEVELS"]
    step = CONFIG["GRID_STEP_PIPS"]

    levels = []
    for i in range(1, n + 1):
        levels.append({"level": -i, "price": round(mid - i * step * pip, 5), "type": "BUY"})
        levels.append({"level": +i, "price": round(mid + i * step * pip, 5), "type": "SELL"})

    db_set_grid(uid, {
        "symbol"  : symbol,
        "lot_size": CONFIG["GRID_LOT"],
        "tp_pips" : CONFIG["GRID_TP_PIPS"],
        "mid"     : mid,
        "levels"  : levels,
        "placed"  : [],
    })

    ev = threading.Event()
    _grid_threads[uid] = ev
    threading.Thread(target=_grid_loop, args=(uid, ev), daemon=True).start()

def stop_grid(uid: int):
    ev = _grid_threads.pop(uid, None)
    if ev:
        ev.set()
    db_set_grid(uid, None)

# ═══════════════════════════════════════════════════════════════
#  DCA ENGINE
# ═══════════════════════════════════════════════════════════════
_dca_threads: dict = {}

def _dca_loop(uid: int, stop_event: threading.Event):
    log.info(f"[DCA] Started uid={uid}")
    pip = 0.0001

    while not stop_event.is_set():
        try:
            sess = db_get_dca(uid)
            if not sess:
                break
            if sess["order_count"] >= sess["max_orders"]:
                stop_dca(uid)
                _send_notif(uid, "📥 *DCA selesai* — max orders tercapai")
                break

            cur  = mt5_price(sess["symbol"])
            drop = (sess["last_price"] - cur["ask"]) / pip
            if drop >= sess["step_pips"]:
                next_lot = round(sess["orders"][-1]["lot"] * sess["multiplier"], 2)
                res = mt5_place_order(
                    symbol=sess["symbol"], order_type="BUY",
                    lot=next_lot, sl=0, tp=0,
                    comment=f"TGBot_DCA_{sess['order_count']}", magic=CONFIG["MAGIC"]
                )
                # Recalculate average
                total_cost = sum(o["lot"] * o["price"] for o in sess["orders"]) + next_lot * cur["ask"]
                total_lots = sum(o["lot"] for o in sess["orders"]) + next_lot
                avg        = total_cost / total_lots

                sess["orders"].append({"lot": next_lot, "price": cur["ask"], "ticket": res["ticket"]})
                sess["order_count"] += 1
                sess["last_price"]   = cur["ask"]
                sess["avg_price"]    = avg
                sess["total_lots"]   = total_lots
                db_set_dca(uid, sess)

                _send_notif(uid,
                    f"📥 *DCA Order #{sess['order_count']}*\n"
                    f"BUY `{next_lot}` lot @ `{cur['ask']:.5f}`\n"
                    f"Avg: `{avg:.5f}` | Total: `{total_lots:.2f}` lot"
                )
        except Exception as ex:
            log.error(f"[DCA] Loop error: {ex}")
        stop_event.wait(3)

    log.info(f"[DCA] Stopped uid={uid}")

def start_dca(uid: int, symbol: str):
    stop_dca(uid)
    cur  = mt5_price(symbol)
    entry = cur["ask"]

    res = mt5_place_order(
        symbol=symbol, order_type="BUY",
        lot=CONFIG["DCA_INIT_LOT"], sl=0, tp=0,
        comment="TGBot_DCA_0", magic=CONFIG["MAGIC"]
    )
    db_set_dca(uid, {
        "symbol"     : symbol,
        "multiplier" : CONFIG["DCA_MULTIPLIER"],
        "step_pips"  : CONFIG["DCA_STEP_PIPS"],
        "max_orders" : CONFIG["DCA_MAX_ORDERS"],
        "order_count": 1,
        "last_price" : entry,
        "orders"     : [{"lot": CONFIG["DCA_INIT_LOT"], "price": entry, "ticket": res["ticket"]}],
        "total_lots" : CONFIG["DCA_INIT_LOT"],
        "avg_price"  : entry,
    })
    _send_notif(uid,
        f"📥 *DCA Started*\n"
        f"Order #1 | BUY `{CONFIG['DCA_INIT_LOT']}` lot @ `{entry:.5f}`\n{symbol}"
    )
    ev = threading.Event()
    _dca_threads[uid] = ev
    threading.Thread(target=_dca_loop, args=(uid, ev), daemon=True).start()

def stop_dca(uid: int):
    ev = _dca_threads.pop(uid, None)
    if ev:
        ev.set()
    db_set_dca(uid, None)

# ═══════════════════════════════════════════════════════════════
#  FORMATTER + KEYBOARDS
# ═══════════════════════════════════════════════════════════════
def fmt_account(info: dict) -> str:
    pe = "📈" if info["profit"] >= 0 else "📉"
    ps = "+" if info["profit"] >= 0 else ""
    ml = f"{info['margin_lvl']:.0f}%" if info["margin_lvl"] else "N/A"
    return (
        f"💼 *Informasi Akun MT5*\n{'─'*28}\n"
        f"👤 Nama   : `{info['name']}`\n"
        f"🔢 Login  : `{info['login']}`\n"
        f"🏦 Server : `{info['server']}`\n\n"
        f"💵 Balance    : `{info['balance']:.2f} {info['currency']}`\n"
        f"💹 Equity     : `{info['equity']:.2f} {info['currency']}`\n"
        f"{pe} Profit    : `{ps}{info['profit']:.2f} {info['currency']}`\n"
        f"📊 Margin     : `{info['margin']:.2f} {info['currency']}`\n"
        f"🆓 Free Margin: `{info['free_margin']:.2f} {info['currency']}`\n"
        f"📉 Margin Lvl : `{ml}`\n"
        f"⚡ Leverage   : `1:{info['leverage']}`"
    )

def fmt_positions(positions: list) -> str:
    if not positions:
        return "📭 *Tidak ada posisi terbuka*"
    msg = f"📊 *Posisi Terbuka ({len(positions)})*\n{'─'*28}\n\n"
    for p in positions:
        is_buy = p.type == mt5.POSITION_TYPE_BUY
        arrow  = "📈" if is_buy else "📉"
        pe     = "✅" if p.profit >= 0 else "❌"
        ps     = "+" if p.profit >= 0 else ""
        msg   += (
            f"{arrow} *{p.symbol}* | {'BUY' if is_buy else 'SELL'} | {p.volume} lot\n"
            f"├ Ticket: `{p.ticket}`\n"
            f"├ Open: `{p.price_open}` | Cur: `{p.price_current}`\n"
            f"├ SL: `{p.sl or '–'}` | TP: `{p.tp or '–'}`\n"
            f"└ {pe} P/L: `{ps}{p.profit:.2f} USD`\n\n"
        )
    return msg

def fmt_settings(s: dict) -> str:
    auto  = "🟢 AKTIF"  if s["auto"]     else "🔴 NONAKTIF"
    trail = "🟢 ON"     if s["trailing"] else "🔴 OFF"
    return (
        f"⚙️ *Pengaturan Trading*\n{'─'*28}\n"
        f"📌 Symbol   : `{s['symbol']}`\n"
        f"📦 Lot      : `{s['lot']}`\n"
        f"🎯 TP       : `{s['tp']} pips`\n"
        f"🛡️ SL       : `{s['sl']} pips`\n"
        f"🧠 Strategi : `{s['strategy']}`\n"
        f"🔢 Max Trades: `{s['max_trades']}`\n"
        f"📉 Max Loss : `{s['max_loss']}%/hari`\n"
        f"{trail} Trailing  : `{s['trail_pips']} pips`\n\n"
        f"🤖 Auto Trade: *{auto}*"
    )

def fmt_history(trades: list) -> str:
    if not trades:
        return "📭 Belum ada riwayat trade"
    msg = f"📋 *Riwayat Trade*\n{'─'*28}\n\n"
    for t in reversed(trades[-8:]):
        e   = "📈" if t["type"] == "BUY" else "📉"
        dt  = t.get("time", "–")[:16]
        lat = f" ⚡{t['latency_ms']}ms" if t.get("latency_ms") else ""
        msg += (
            f"{e} `{t['symbol']}` | {t['type']} | {t['lot']} lot\n"
            f"├ {t['strategy']}{lat}\n"
            f"└ {dt}\n\n"
        )
    return msg

def fmt_analysis(s: dict, sym: str) -> str:
    t_emoji = "🐂" if s["trend"] == "BULL" else ("🐻" if s["trend"] == "BEAR" else "⚖️")
    r = s["rsi"]
    rsi_lbl = "🔴 Overbought" if r > 70 else ("🔵 Oversold" if r < 30 else "⚪ Neutral")
    bb_lbl  = {"UPPER": "🔴 Upper", "LOWER": "🟢 Lower", "MIDDLE": "⚪ Middle"}[s["bb_pos"]]
    return (
        f"🔬 *Analisis Real-time: {sym}*\n{'─'*28}\n"
        f"💰 Harga   : `{s['price']:.5f}`\n"
        f"{t_emoji} Trend   : `{s['trend']}`\n\n"
        f"📊 *Indikator:*\n"
        f"• EMA 9  : `{s['ema9']}`\n"
        f"• EMA 21 : `{s['ema21']}`\n"
        f"• RSI(14): `{s['rsi']}` {rsi_lbl}\n"
        f"• MACD   : `{s['macd_hist']}`\n"
        f"• BB Pos : {bb_lbl}\n"
        f"• ATR    : `{s['atr']}`\n"
        f"• Volume : `{s['vol_ratio']}x avg`"
    )

def fmt_backtest(r: dict, sym: str, strat: str, days: int) -> str:
    wr_e = "🟢" if r["win_rate"] >= 55 else ("🟡" if r["win_rate"] >= 45 else "🔴")
    pf   = r["profit_factor"]
    pf_e = "🟢" if (pf != float("inf") and pf >= 1.5) else "🟡"
    pnl_s = f"+{r['total_pnl']}" if r["total_pnl"] >= 0 else str(r["total_pnl"])
    return (
        f"📊 *Hasil Backtest*\n{'─'*28}\n"
        f"📌 Symbol   : `{sym}`\n"
        f"🧠 Strategi : `{STRATEGY_NAMES.get(strat, strat)}`\n"
        f"📅 Periode  : `{days} hari`\n\n"
        f"🔢 Total Trade   : `{r['total']}`\n"
        f"{wr_e} Win Rate    : `{r['win_rate']}%` ({r['wins']}W / {r['losses']}L)\n"
        f"{pf_e} Profit Factor: `{pf}`\n\n"
        f"💰 Total P/L    : `{pnl_s} USD`\n"
        f"💵 Final Balance: `{r['final_balance']} USD`\n"
        f"📉 Max Drawdown : `{r['max_dd']} USD`"
    )

# ── Keyboards ─────────────────────────────────────────────────
def kb_main():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("💼 Akun",      callback_data="account"),
         InlineKeyboardButton("📊 Posisi",    callback_data="positions")],
        [InlineKeyboardButton("🔬 Analisis",  callback_data="analysis"),
         InlineKeyboardButton("📋 Riwayat",   callback_data="history")],
        [InlineKeyboardButton("🟢 Start Bot", callback_data="start_bot"),
         InlineKeyboardButton("🔴 Stop Bot",  callback_data="stop_bot")],
        [InlineKeyboardButton("📈 BUY Manual",callback_data="manual_buy"),
         InlineKeyboardButton("📉 SELL Manual",callback_data="manual_sell")],
        [InlineKeyboardButton("🎲 Grid",      callback_data="grid_menu"),
         InlineKeyboardButton("📥 DCA",       callback_data="dca_menu")],
        [InlineKeyboardButton("🧪 Backtest",  callback_data="backtest_menu"),
         InlineKeyboardButton("⚙️ Settings",  callback_data="settings")],
        [InlineKeyboardButton("❌ Close Semua",callback_data="close_all")],
    ])

def kb_settings():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📌 Symbol",    callback_data="set_symbol"),
         InlineKeyboardButton("📦 Lot",       callback_data="set_lot")],
        [InlineKeyboardButton("🎯 TP (pips)", callback_data="set_tp"),
         InlineKeyboardButton("🛡️ SL (pips)", callback_data="set_sl")],
        [InlineKeyboardButton("🧠 Strategi",  callback_data="set_strategy"),
         InlineKeyboardButton("🔢 Max Trades",callback_data="set_max_trades")],
        [InlineKeyboardButton("↔️ Trailing",  callback_data="toggle_trail"),
         InlineKeyboardButton("📉 Max Loss%", callback_data="set_max_loss")],
        [InlineKeyboardButton("◀️ Kembali",   callback_data="main_menu")],
    ])

def kb_symbols():
    syms = [
        ["EURUSD", "GBPUSD", "USDJPY"],
        ["XAUUSD", "XAGUSD", "USDCAD"],
        ["AUDUSD", "NZDUSD", "USDCHF"],
        ["GBPJPY", "EURJPY", "CADJPY"],
        ["BTCUSD", "ETHUSD", "US30"],
        ["NAS100", "SPX500", "CRUDE"],
    ]
    rows = [[InlineKeyboardButton(s, callback_data=f"sym_{s}") for s in row] for row in syms]
    rows.append([InlineKeyboardButton("◀️ Kembali", callback_data="settings")])
    return InlineKeyboardMarkup(rows)

def kb_strategies():
    rows = [
        [InlineKeyboardButton(v, callback_data=f"strat_{k}")]
        for k, v in STRATEGY_NAMES.items()
    ]
    rows.append([InlineKeyboardButton("◀️ Kembali", callback_data="settings")])
    return InlineKeyboardMarkup(rows)

def kb_back(to="main_menu"):
    return InlineKeyboardMarkup([[InlineKeyboardButton("◀️ Kembali", callback_data=to)]])

# ═══════════════════════════════════════════════════════════════
#  TELEGRAM BOT HANDLERS
# ═══════════════════════════════════════════════════════════════
# input state per user
_user_state: dict = {}

def _check_admin(uid: int) -> bool:
    return uid == CONFIG["ADMIN_ID"]

async def _notif_callback(uid: int, msg: str):
    await _app.bot.send_message(uid, msg, parse_mode=ParseMode.MARKDOWN)

# ── /start ────────────────────────────────────────────────────
async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid  = update.effective_user.id
    name = update.effective_user.first_name or "Trader"
    if not _check_admin(uid):
        await update.message.reply_text("⛔ Akses ditolak.")
        return
    msg = (
        f"👋 *Halo, {name}!*\n"
        f"🤖 *MT5 Auto Trading Bot — Python Edition*\n"
        f"Basis: MetaTrader5 Official Library\n\n"
        f"Gunakan menu di bawah untuk mulai:"
    )
    await update.message.reply_text(msg, parse_mode=ParseMode.MARKDOWN, reply_markup=kb_main())

# ── /help ─────────────────────────────────────────────────────
async def cmd_help(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        f"📖 *Daftar Perintah*\n{'─'*28}\n\n"
        f"*Trading:*\n"
        f"/start — Menu utama\n"
        f"/account — Info akun\n"
        f"/positions — Posisi terbuka\n"
        f"/startbot — Mulai auto trading\n"
        f"/stopbot — Stop auto trading\n"
        f"/buy — BUY manual\n"
        f"/sell — SELL manual\n"
        f"/closeall — Tutup semua posisi\n"
        f"/close TICKET — Tutup posisi tertentu\n\n"
        f"*Strategi Khusus:*\n"
        f"/grid — Mulai grid trading\n"
        f"/stopgrid — Stop grid\n"
        f"/dca — Mulai DCA\n"
        f"/stopdca — Stop DCA\n\n"
        f"*Analisis:*\n"
        f"/analysis — Analisis teknikal\n"
        f"/backtest — Uji strategi historis\n"
        f"/history — Riwayat trade\n\n"
        f"*Shortcut:*\n"
        f"/trade SYMBOL — Ganti pair\n"
        f"  contoh: `/trade xauusd`\n"
        f"/status — Status bot",
        parse_mode=ParseMode.MARKDOWN
    )

# ── /account ──────────────────────────────────────────────────
async def cmd_account(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not _check_admin(uid): return
    m = await update.message.reply_text("⏳ Mengambil info akun...")
    try:
        info = mt5_account_info()
        await m.edit_text(fmt_account(info), parse_mode=ParseMode.MARKDOWN, reply_markup=kb_main())
    except Exception as e:
        await m.edit_text(f"❌ {e}")

# ── /positions ─────────────────────────────────────────────────
async def cmd_positions(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not _check_admin(uid): return
    pos = mt5_positions()
    await update.message.reply_text(
        fmt_positions(pos), parse_mode=ParseMode.MARKDOWN,
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("🔄 Refresh",    callback_data="positions")],
            [InlineKeyboardButton("❌ Close Semua", callback_data="close_all")],
            [InlineKeyboardButton("◀️ Menu",       callback_data="main_menu")],
        ])
    )

# ── /startbot & /stopbot ───────────────────────────────────────
async def cmd_startbot(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not _check_admin(uid): return
    db_set_settings(uid, {"auto": True})
    start_auto(uid)
    s = db_get_settings(uid)
    await update.message.reply_text(
        f"🟢 *Auto Trading AKTIF!*\n\n"
        f"📌 `{s['symbol']}` | 🧠 `{s['strategy']}`\n"
        f"📦 `{s['lot']}` lot | ⏱ scan 1 detik | 🔔 notif P/L 5 detik",
        parse_mode=ParseMode.MARKDOWN, reply_markup=kb_main()
    )

async def cmd_stopbot(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not _check_admin(uid): return
    db_set_settings(uid, {"auto": False})
    stop_auto(uid)
    await update.message.reply_text(
        "🔴 *Auto Trading DIHENTIKAN*", parse_mode=ParseMode.MARKDOWN, reply_markup=kb_main()
    )

# ── /buy & /sell ───────────────────────────────────────────────
async def cmd_buy(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await _manual_trade(update, "BUY")

async def cmd_sell(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await _manual_trade(update, "SELL")

async def _manual_trade(update: Update, order_type: str):
    uid = update.effective_user.id
    if not _check_admin(uid): return
    s   = db_get_settings(uid)
    m   = await update.message.reply_text(f"⏳ Membuka {order_type} {s['symbol']}...")
    try:
        sym  = mt5_symbol_info(s["symbol"])
        pr   = mt5_price(s["symbol"])
        entry = pr["ask"] if order_type == "BUY" else pr["bid"]
        sl, tp = calc_sl_tp(entry, order_type, None, s, sym.digits)
        res  = mt5_place_order(
            symbol=s["symbol"], order_type=order_type, lot=s["lot"],
            sl=sl, tp=tp, comment="TGBot_Manual", magic=CONFIG["MAGIC"]
        )
        e = "📈" if order_type == "BUY" else "📉"
        await m.edit_text(
            f"{e} *{order_type} Dibuka!*\n"
            f"`{s['symbol']}` | {s['lot']} lot\n"
            f"Entry: `{res['price']}` | SL: `{sl}` | TP: `{tp}`\n"
            f"Ticket: `{res['ticket']}` | ⚡ `{res['latency_ms']}ms`",
            parse_mode=ParseMode.MARKDOWN, reply_markup=kb_main()
        )
    except Exception as e:
        await m.edit_text(f"❌ {e}")

# ── /closeall & /close ─────────────────────────────────────────
async def cmd_closeall(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not _check_admin(uid): return
    m  = await update.message.reply_text("⏳ Menutup semua posisi...")
    ok, fail = mt5_close_all(magic=CONFIG["MAGIC"])
    await m.edit_text(f"✅ Ditutup: {ok} | ❌ Gagal: {fail}")

async def cmd_close(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not _check_admin(uid): return
    args = ctx.args
    if not args:
        await update.message.reply_text("Gunakan: `/close TICKET`", parse_mode=ParseMode.MARKDOWN)
        return
    try:
        mt5_close_position(int(args[0]))
        await update.message.reply_text(f"✅ Ticket `{args[0]}` ditutup", parse_mode=ParseMode.MARKDOWN)
    except Exception as e:
        await update.message.reply_text(f"❌ {e}")

# ── /trade SYMBOL ──────────────────────────────────────────────
async def cmd_trade(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not _check_admin(uid): return
    if not ctx.args:
        await update.message.reply_text("Contoh: `/trade XAUUSD`", parse_mode=ParseMode.MARKDOWN)
        return
    sym = ctx.args[0].upper()
    db_set_settings(uid, {"symbol": sym})
    await update.message.reply_text(
        f"✅ Symbol diubah ke *{sym}*", parse_mode=ParseMode.MARKDOWN, reply_markup=kb_main()
    )

# ── /analysis ──────────────────────────────────────────────────
async def cmd_analysis(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not _check_admin(uid): return
    s   = db_get_settings(uid)
    m   = await update.message.reply_text(f"⏳ Menganalisis {s['symbol']}...")
    try:
        df  = mt5_candles(s["symbol"], "H1", 250)
        sum_ = market_summary(df)
        sig  = run_strategy(s["strategy"], df)
        txt  = fmt_analysis(sum_, s["symbol"])
        if sig:
            c  = "✅ Dikonfirmasi" if sig.get("confirmed") else "⚠️ Counter-trend"
            txt += f"\n\n🎯 *Sinyal: {sig['signal']}* {c}\n{sig['reason']}\nStrength: {sig['strength']}"
        else:
            txt += "\n\n⚫ Tidak ada sinyal aktif"
        await m.edit_text(txt, parse_mode=ParseMode.MARKDOWN, reply_markup=kb_back())
    except Exception as e:
        await m.edit_text(f"❌ {e}")

# ── /backtest ──────────────────────────────────────────────────
async def cmd_backtest(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not _check_admin(uid): return
    s   = db_get_settings(uid)
    m   = await update.message.reply_text(
        f"⏳ Backtest `{s['symbol']}` / `{s['strategy']}`...",
        parse_mode=ParseMode.MARKDOWN
    )
    try:
        r = run_backtest(symbol=s["symbol"], strategy=s["strategy"],
                         lot=s["lot"], tp_pips=s["tp"], sl_pips=s["sl"])
        await m.edit_text(
            fmt_backtest(r, s["symbol"], s["strategy"], CONFIG["BT_DAYS"]),
            parse_mode=ParseMode.MARKDOWN, reply_markup=kb_back()
        )
    except Exception as e:
        await m.edit_text(f"❌ {e}")

# ── /grid & /dca ───────────────────────────────────────────────
async def cmd_grid(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not _check_admin(uid): return
    s   = db_get_settings(uid)
    m   = await update.message.reply_text("⏳ Memulai Grid Trading...")
    try:
        start_grid(uid, s["symbol"])
        await m.edit_text(
            f"🎲 *Grid Trading AKTIF*\n\n"
            f"Symbol: `{s['symbol']}`\n"
            f"Levels: ±{CONFIG['GRID_LEVELS']} | Step: {CONFIG['GRID_STEP_PIPS']}p\n"
            f"Lot: {CONFIG['GRID_LOT']} | TP: {CONFIG['GRID_TP_PIPS']}p",
            parse_mode=ParseMode.MARKDOWN, reply_markup=kb_main()
        )
    except Exception as e:
        await m.edit_text(f"❌ {e}")

async def cmd_stopgrid(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not _check_admin(uid): return
    stop_grid(uid)
    await update.message.reply_text("🔴 Grid Trading dihentikan.")

async def cmd_dca(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not _check_admin(uid): return
    s   = db_get_settings(uid)
    m   = await update.message.reply_text("⏳ Memulai DCA...")
    try:
        start_dca(uid, s["symbol"])
        await m.edit_text(
            f"📥 *DCA Trading AKTIF*\n\n"
            f"Symbol: `{s['symbol']}`\n"
            f"Lot awal: {CONFIG['DCA_INIT_LOT']} | Mult: {CONFIG['DCA_MULTIPLIER']}x\n"
            f"Step: {CONFIG['DCA_STEP_PIPS']}p | Max: {CONFIG['DCA_MAX_ORDERS']} orders",
            parse_mode=ParseMode.MARKDOWN, reply_markup=kb_main()
        )
    except Exception as e:
        await m.edit_text(f"❌ {e}")

async def cmd_stopdca(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not _check_admin(uid): return
    stop_dca(uid)
    await update.message.reply_text("🔴 DCA dihentikan.")

# ── /settings ─────────────────────────────────────────────────
async def cmd_settings(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not _check_admin(uid): return
    s   = db_get_settings(uid)
    await update.message.reply_text(
        fmt_settings(s), parse_mode=ParseMode.MARKDOWN, reply_markup=kb_settings()
    )

# ── /history ──────────────────────────────────────────────────
async def cmd_history(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not _check_admin(uid): return
    trades = db_get_trades(uid, 10)
    await update.message.reply_text(
        fmt_history(trades), parse_mode=ParseMode.MARKDOWN, reply_markup=kb_back()
    )

# ── /status ───────────────────────────────────────────────────
async def cmd_status(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not _check_admin(uid): return
    s    = db_get_settings(uid)
    auto = is_auto(uid)
    grid = uid in _grid_threads
    dca  = uid in _dca_threads
    info = mt5_account_info()
    await update.message.reply_text(
        f"📊 *Status Bot*\n{'─'*25}\n"
        f"🔗 MT5    : ✅ `{info['login']}@{info['server']}`\n"
        f"🤖 Auto   : {'🟢 AKTIF' if auto else '🔴 NONAKTIF'}\n"
        f"🎲 Grid   : {'🟢 AKTIF' if grid else '🔴 NONAKTIF'}\n"
        f"📥 DCA    : {'🟢 AKTIF' if dca else '🔴 NONAKTIF'}\n"
        f"📌 Symbol : `{s['symbol']}`\n"
        f"🧠 Strat  : `{s['strategy']}`\n"
        f"📦 Lot    : `{s['lot']}`",
        parse_mode=ParseMode.MARKDOWN, reply_markup=kb_main()
    )

# ── Text handler (settings input) ─────────────────────────────
async def handle_text(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid   = update.effective_user.id
    if not _check_admin(uid): return
    text  = update.message.text.strip()
    state = _user_state.get(uid)
    if not state:
        return

    key_map = {
        "set_lot"       : ("lot",        float),
        "set_tp"        : ("tp",         int),
        "set_sl"        : ("sl",         int),
        "set_max_trades": ("max_trades", int),
        "set_max_loss"  : ("max_loss",   float),
        "set_trail_pips": ("trail_pips", int),
    }

    if state in key_map:
        key, cast = key_map[state]
        try:
            val = cast(text)
        except ValueError:
            await update.message.reply_text("❌ Masukkan angka valid!")
            return
        _user_state.pop(uid, None)
        s = db_get_settings(uid)
        db_set_settings(uid, {key: val})
        s[key] = val
        await update.message.reply_text(
            f"✅ *{key}* → `{val}`\n\n{fmt_settings(s)}",
            parse_mode=ParseMode.MARKDOWN, reply_markup=kb_settings()
        )

# ── Callback query handler ─────────────────────────────────────
async def handle_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q   = update.callback_query
    uid = q.from_user.id
    d   = q.data
    await q.answer()

    if not _check_admin(uid):
        return

    # ── Navigation
    if d == "main_menu":
        await q.edit_message_text("🏠 *Menu Utama*", parse_mode=ParseMode.MARKDOWN, reply_markup=kb_main())
        return

    # ── Account
    if d == "account":
        try:
            info = mt5_account_info()
            await q.edit_message_text(fmt_account(info), parse_mode=ParseMode.MARKDOWN, reply_markup=kb_main())
        except Exception as e:
            await q.edit_message_text(f"❌ {e}")
        return

    # ── Positions
    if d == "positions":
        pos = mt5_positions()
        await q.edit_message_text(
            fmt_positions(pos), parse_mode=ParseMode.MARKDOWN,
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔄 Refresh",    callback_data="positions")],
                [InlineKeyboardButton("❌ Close Semua", callback_data="close_all")],
                [InlineKeyboardButton("◀️ Menu",       callback_data="main_menu")],
            ])
        )
        return

    # ── Analysis
    if d == "analysis":
        s = db_get_settings(uid)
        await q.edit_message_text(f"⏳ Menganalisis {s['symbol']}...")
        try:
            df   = mt5_candles(s["symbol"], "H1", 250)
            sum_ = market_summary(df)
            sig  = run_strategy(s["strategy"], df)
            txt  = fmt_analysis(sum_, s["symbol"])
            if sig:
                txt += f"\n\n🎯 *Sinyal: {sig['signal']}*\n{sig['reason']}"
            else:
                txt += "\n\n⚫ Tidak ada sinyal"
            await q.edit_message_text(txt, parse_mode=ParseMode.MARKDOWN, reply_markup=kb_back())
        except Exception as e:
            await q.edit_message_text(f"❌ {e}")
        return

    # ── History
    if d == "history":
        trades = db_get_trades(uid, 10)
        await q.edit_message_text(fmt_history(trades), parse_mode=ParseMode.MARKDOWN, reply_markup=kb_back())
        return

    # ── Start/Stop bot
    if d == "start_bot":
        db_set_settings(uid, {"auto": True})
        start_auto(uid)
        s = db_get_settings(uid)
        await q.edit_message_text(
            f"🟢 *Auto Trading AKTIF!*\n\n`{s['symbol']}` | `{s['strategy']}`\n`{s['lot']}` lot | scan 1s | notif 5s",
            parse_mode=ParseMode.MARKDOWN, reply_markup=kb_main()
        )
        return

    if d == "stop_bot":
        db_set_settings(uid, {"auto": False})
        stop_auto(uid)
        await q.edit_message_text("🔴 *Auto Trading DIHENTIKAN*", parse_mode=ParseMode.MARKDOWN, reply_markup=kb_main())
        return

    # ── Manual trade
    if d in ("manual_buy", "manual_sell"):
        otype = "BUY" if d == "manual_buy" else "SELL"
        s     = db_get_settings(uid)
        await q.edit_message_text(f"⏳ Membuka {otype} {s['symbol']}...")
        try:
            sym  = mt5_symbol_info(s["symbol"])
            pr   = mt5_price(s["symbol"])
            entry = pr["ask"] if otype == "BUY" else pr["bid"]
            sl, tp = calc_sl_tp(entry, otype, None, s, sym.digits)
            res  = mt5_place_order(s["symbol"], otype, s["lot"], sl, tp, "TGBot_Manual")
            e = "📈" if otype == "BUY" else "📉"
            await q.edit_message_text(
                f"{e} *{otype} Dibuka!*\n`{s['symbol']}` | {s['lot']} lot\nEntry: `{res['price']}` | SL: `{sl}` | TP: `{tp}`\n⚡ `{res['latency_ms']}ms`",
                parse_mode=ParseMode.MARKDOWN, reply_markup=kb_main()
            )
        except Exception as e:
            await q.edit_message_text(f"❌ {e}")
        return

    # ── Close all
    if d == "close_all":
        await q.edit_message_text(
            "⚠️ Yakin tutup *semua* posisi?", parse_mode=ParseMode.MARKDOWN,
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("✅ Ya", callback_data="confirm_close_all"),
                 InlineKeyboardButton("❌ Batal", callback_data="positions")],
            ])
        )
        return

    if d == "confirm_close_all":
        ok, fail = mt5_close_all(magic=CONFIG["MAGIC"])
        await q.edit_message_text(f"✅ Ditutup: {ok} | ❌ Gagal: {fail}", reply_markup=kb_main())
        return

    # ── Grid menu
    if d == "grid_menu":
        s      = db_get_settings(uid)
        active = uid in _grid_threads
        await q.edit_message_text(
            f"🎲 *Grid Trading*\n\nSymbol: `{s['symbol']}`\nLevels: ±{CONFIG['GRID_LEVELS']} | Step: {CONFIG['GRID_STEP_PIPS']}p\nStatus: {'🟢 AKTIF' if active else '🔴 NONAKTIF'}",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔴 Stop Grid" if active else "🟢 Start Grid",
                                      callback_data="stop_grid" if active else "start_grid")],
                [InlineKeyboardButton("◀️ Kembali", callback_data="main_menu")],
            ])
        )
        return

    if d == "start_grid":
        s = db_get_settings(uid)
        try:
            start_grid(uid, s["symbol"])
            await q.edit_message_text(f"🎲 *Grid AKTIF* — {s['symbol']}", parse_mode=ParseMode.MARKDOWN, reply_markup=kb_main())
        except Exception as e:
            await q.edit_message_text(f"❌ {e}")
        return

    if d == "stop_grid":
        stop_grid(uid)
        await q.edit_message_text("🔴 Grid dihentikan.", reply_markup=kb_main())
        return

    # ── DCA menu
    if d == "dca_menu":
        s      = db_get_settings(uid)
        active = uid in _dca_threads
        await q.edit_message_text(
            f"📥 *DCA Trading*\n\nSymbol: `{s['symbol']}`\nLot: {CONFIG['DCA_INIT_LOT']} × {CONFIG['DCA_MULTIPLIER']}\nStatus: {'🟢 AKTIF' if active else '🔴 NONAKTIF'}",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔴 Stop DCA" if active else "🟢 Start DCA",
                                      callback_data="stop_dca" if active else "start_dca")],
                [InlineKeyboardButton("◀️ Kembali", callback_data="main_menu")],
            ])
        )
        return

    if d == "start_dca":
        s = db_get_settings(uid)
        try:
            start_dca(uid, s["symbol"])
            await q.edit_message_text(f"📥 *DCA AKTIF* — {s['symbol']}", parse_mode=ParseMode.MARKDOWN, reply_markup=kb_main())
        except Exception as e:
            await q.edit_message_text(f"❌ {e}")
        return

    if d == "stop_dca":
        stop_dca(uid)
        await q.edit_message_text("🔴 DCA dihentikan.", reply_markup=kb_main())
        return

    # ── Backtest menu
    if d == "backtest_menu":
        s = db_get_settings(uid)
        await q.edit_message_text(
            f"🧪 *Backtest*\n\nSymbol: `{s['symbol']}`\nStrategi: `{s['strategy']}`\nPeriode: {CONFIG['BT_DAYS']} hari",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("▶️ Jalankan", callback_data="run_backtest")],
                [InlineKeyboardButton("◀️ Kembali",  callback_data="main_menu")],
            ])
        )
        return

    if d == "run_backtest":
        s = db_get_settings(uid)
        await q.edit_message_text("⏳ Menjalankan backtest...")
        try:
            r = run_backtest(symbol=s["symbol"], strategy=s["strategy"],
                             lot=s["lot"], tp_pips=s["tp"], sl_pips=s["sl"])
            await q.edit_message_text(
                fmt_backtest(r, s["symbol"], s["strategy"], CONFIG["BT_DAYS"]),
                parse_mode=ParseMode.MARKDOWN, reply_markup=kb_back()
            )
        except Exception as e:
            await q.edit_message_text(f"❌ {e}")
        return

    # ── Settings
    if d == "settings":
        s = db_get_settings(uid)
        await q.edit_message_text(fmt_settings(s), parse_mode=ParseMode.MARKDOWN, reply_markup=kb_settings())
        return

    if d == "set_symbol":
        await q.edit_message_text("📌 *Pilih Symbol:*", parse_mode=ParseMode.MARKDOWN, reply_markup=kb_symbols())
        return

    if d.startswith("sym_"):
        sym = d[4:]
        s   = db_get_settings(uid)
        db_set_settings(uid, {"symbol": sym})
        s["symbol"] = sym
        await q.edit_message_text(f"✅ Symbol → `{sym}`\n\n{fmt_settings(s)}", parse_mode=ParseMode.MARKDOWN, reply_markup=kb_settings())
        return

    if d == "set_strategy":
        await q.edit_message_text("🧠 *Pilih Strategi:*", parse_mode=ParseMode.MARKDOWN, reply_markup=kb_strategies())
        return

    if d.startswith("strat_"):
        strat = d[6:]
        s     = db_get_settings(uid)
        db_set_settings(uid, {"strategy": strat})
        s["strategy"] = strat
        await q.edit_message_text(
            f"✅ Strategi → `{STRATEGY_NAMES.get(strat, strat)}`\n\n{fmt_settings(s)}",
            parse_mode=ParseMode.MARKDOWN, reply_markup=kb_settings()
        )
        return

    if d == "toggle_trail":
        s   = db_get_settings(uid)
        new = not s["trailing"]
        db_set_settings(uid, {"trailing": new})
        s["trailing"] = new
        await q.edit_message_text(
            f"{'🟢' if new else '🔴'} Trailing Stop: *{'ON' if new else 'OFF'}*\n\n{fmt_settings(s)}",
            parse_mode=ParseMode.MARKDOWN, reply_markup=kb_settings()
        )
        return

    # Numeric input prompts
    prompts = {
        "set_lot"       : ("Lot Size",        "0.01"),
        "set_tp"        : ("Take Profit (pips)","50"),
        "set_sl"        : ("Stop Loss (pips)", "30"),
        "set_max_trades": ("Max Open Trades",  "3"),
        "set_max_loss"  : ("Max Daily Loss (%)", "5"),
        "set_trail_pips": ("Trailing Stop (pips)", "20"),
    }
    if d in prompts:
        label, example = prompts[d]
        _user_state[uid] = d
        await q.message.reply_text(
            f"✏️ Masukkan *{label}*:\n_(Contoh: `{example}`)_",
            parse_mode=ParseMode.MARKDOWN
        )
        return

# ═══════════════════════════════════════════════════════════════
#  MAIN
# ═══════════════════════════════════════════════════════════════
_app  = None
_loop = None

def main():
    global _app, _loop, _notif_cb

    # Validate config
    if CONFIG["TELEGRAM_TOKEN"].startswith("ISI_"):
        print("ERROR: Isi CONFIG['TELEGRAM_TOKEN'] di baris atas file!")
        sys.exit(1)

    # Init MT5
    log.info("Menginisialisasi MetaTrader5...")
    if not mt5_init():
        log.error("Gagal konek ke MT5. Pastikan MT5 terminal sudah buka & login!")
        sys.exit(1)

    # Build Telegram app
    _app = Application.builder().token(CONFIG["TELEGRAM_TOKEN"]).build()

    # Register handlers
    _app.add_handler(CommandHandler("start",    cmd_start))
    _app.add_handler(CommandHandler("help",     cmd_help))
    _app.add_handler(CommandHandler("account",  cmd_account))
    _app.add_handler(CommandHandler("positions",cmd_positions))
    _app.add_handler(CommandHandler("startbot", cmd_startbot))
    _app.add_handler(CommandHandler("stopbot",  cmd_stopbot))
    _app.add_handler(CommandHandler("buy",      cmd_buy))
    _app.add_handler(CommandHandler("sell",     cmd_sell))
    _app.add_handler(CommandHandler("closeall", cmd_closeall))
    _app.add_handler(CommandHandler("close",    cmd_close))
    _app.add_handler(CommandHandler("trade",    cmd_trade))
    _app.add_handler(CommandHandler("analysis", cmd_analysis))
    _app.add_handler(CommandHandler("backtest", cmd_backtest))
    _app.add_handler(CommandHandler("grid",     cmd_grid))
    _app.add_handler(CommandHandler("stopgrid", cmd_stopgrid))
    _app.add_handler(CommandHandler("dca",      cmd_dca))
    _app.add_handler(CommandHandler("stopdca",  cmd_stopdca))
    _app.add_handler(CommandHandler("settings", cmd_settings))
    _app.add_handler(CommandHandler("history",  cmd_history))
    _app.add_handler(CommandHandler("status",   cmd_status))
    _app.add_handler(CallbackQueryHandler(handle_callback))
    _app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))

    # Set notification callback
    async def _notif(uid: int, msg: str):
        await _app.bot.send_message(uid, msg, parse_mode=ParseMode.MARKDOWN)

    _notif_cb = _notif

    # Store event loop for cross-thread usage
    async def _post_init(app):
        global _loop
        _loop = asyncio.get_event_loop()

    _app.post_init = _post_init

    log.info("=" * 50)
    log.info("  MT5 Telegram Bot (Python) — STARTED")
    log.info(f"  Admin ID : {CONFIG['ADMIN_ID']}")
    log.info("  Kirim /start di Telegram")
    log.info("=" * 50)

    try:
        _app.run_polling(allowed_updates=Update.ALL_TYPES)
    except KeyboardInterrupt:
        log.info("Bot dihentikan oleh user")
    finally:
        mt5_shutdown()
        log.info("MT5 shutdown. Bye!")

if __name__ == "__main__":
    main()
