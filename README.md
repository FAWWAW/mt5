# 🤖 MT5 Telegram Auto Trading Bot — Python Edition

Bot trading otomatis MetaTrader 5 menggunakan library **official** dari MetaTrader.

---

## ⚠️ SYARAT SISTEM

| Syarat | Keterangan |
|--------|-----------|
| **OS** | Windows 10 / 11 (MetaTrader5 Python library hanya support Windows) |
| **Python** | 3.10 atau lebih baru |
| **MT5 Terminal** | Sudah terinstall dan **sudah login** sebelum jalankan bot |

> MetaTrader5 Python library berkomunikasi langsung dengan MT5 terminal yang berjalan di PC yang sama.

---

## 🚀 Cara Install

### 1. Install Python dependencies
```
pip install -r requirements.txt
```

### 2. Edit CONFIG di `bot.py`

Buka `bot.py`, cari bagian `CONFIG = {` di baris paling atas:

```python
CONFIG = {
    "TELEGRAM_TOKEN" : "ISI_TOKEN_BOT_TELEGRAM",   # dari @BotFather
    "ADMIN_ID"       : 123456789,                   # Telegram user ID kamu

    "MT5_PATH"       : r"C:\Program Files\MetaTrader 5\terminal64.exe",
    "MT5_LOGIN"      : 5049707757,
    "MT5_PASSWORD"   : "password_kamu",
    "MT5_SERVER"     : "MetaQuotes-Demo",
    ...
}
```

**Cara dapat token Telegram:**
1. Chat `@BotFather` → `/newbot`
2. Copy token yang diberikan

**Cara dapat Telegram User ID:**
1. Chat `@userinfobot`
2. Copy angka "Id"

### 3. Pastikan MT5 Terminal sudah terbuka & login

### 4. Jalankan bot
```
python bot.py
```

---

## 📱 Perintah Telegram

| Perintah | Fungsi |
|---------|--------|
| `/start` | Menu utama |
| `/account` | Info balance & akun MT5 |
| `/positions` | Posisi terbuka |
| `/startbot` | Mulai auto trading |
| `/stopbot` | Stop auto trading |
| `/buy` | BUY manual |
| `/sell` | SELL manual |
| `/closeall` | Tutup semua posisi |
| `/close TICKET` | Tutup posisi tertentu |
| `/trade SYMBOL` | Ganti pair (misal: `/trade xauusd`) |
| `/analysis` | Analisis teknikal real-time |
| `/backtest` | Uji strategi dengan data historis |
| `/grid` | Mulai grid trading |
| `/stopgrid` | Stop grid |
| `/dca` | Mulai DCA |
| `/stopdca` | Stop DCA |
| `/settings` | Pengaturan bot |
| `/history` | Riwayat trade |
| `/status` | Status semua fitur |

---

## 🧠 Strategi Trading

| Kode | Nama | Timeframe |
|------|------|-----------|
| `EMA_CROSS` | EMA (9/21) Cross + RSI | H1 |
| `RSI` | RSI Reversal (30/70) | H1 |
| `MACD` | MACD Signal Cross | H1 |
| `BOLLINGER` | Bollinger Bands (20,2) | H1 |
| `SCALPING` | Stochastic (5,3) | M5 |

---

## ✨ Fitur

- ⚡ **Entry 1 detik** — scan sinyal setiap detik
- 🔔 **Notif P/L setiap 5 detik** — update profit/loss real-time
- 🛡️ **Risk management** — max loss harian, max open trades
- 📊 **Analisis teknikal** — EMA, RSI, MACD, BB, Stochastic, ATR, Volume
- 🎲 **Grid Trading** — order otomatis di level harga
- 📥 **DCA** — averaging ke bawah dengan lot multiplier
- 🧪 **Backtest** — uji strategi dengan data historis MT5
- 📌 **Ganti pair** — `/trade xauusd` kapan saja

---

## 🔧 Troubleshooting

**"MT5 initialize failed"**
→ Pastikan MetaTrader 5 sudah terinstall dan terminal sudah terbuka

**"MT5 login failed"**
→ Cek login, password, server name di CONFIG

**"No matching distribution found for MetaTrader5"**
→ Kamu menjalankan di Linux/Mac. Pindah ke Windows!

**Bot tidak response**
→ Cek TELEGRAM_TOKEN dan ADMIN_ID sudah benar
