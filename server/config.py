import dotenv
import os

dotenv.load_dotenv()

# Frontend port and address
PORT = os.getenv("PORT")
ADDRESS = os.getenv("ADDRESS")

# Alpaca creds for live market data
ALPACA_API_KEY = os.getenv("ALPACA_API_KEY")
ALPACA_SECRET = os.getenv("ALPACA_SECRET")

# Where ticks come from: "alpaca" (live market) or "random" (simulated, works after hours)
DATA_SOURCE = os.getenv("DATA_SOURCE", "alpaca").strip().lower()

# Calendar days of 1 minute bars loaded at startup. Enough to warm up the 1hr indicators
BACKFILL_DAYS = 15

# Candles kept per interval: 1s covers the last hour, 5s and 15s the trading day
HISTORY_SIZE = {1: 3600, 5: 5000, 15: 2200}
DEFAULT_HISTORY_SIZE = 1000

# Indicator periods, in candles. Labels live in client/src/indicators/definitions.js
EMA_FAST, EMA_SLOW = 9, 20
RSI_PERIOD = 14
MACD_FAST, MACD_SLOW, MACD_SIGNAL = 12, 26, 9
ATR_PERIOD = 14
RVOL_PERIOD = 20

# Minutes after the 9:30 ET open that make up the opening range
OPENING_RANGE_MINUTES = 15

# Supported intervals, and their labels for the frontend
AVAILABLE_INTERVALS_MAP = [
    {"value": 1, "label": "1s"},
    {"value": 5, "label": "5s"},
    {"value": 15, "label": "15s"},
    {"value": 60, "label": "1m"},
    {"value": 300, "label": "5m"},
    {"value": 900, "label": "15m"},
    {"value": 3600, "label": "1hr"},
]

# Pure numbers, for backend use
AVAILABLE_INTERVALS = [i["value"] for i in AVAILABLE_INTERVALS_MAP]

# Available symbols
AVAILABLE_SYMBOLS = ["AAPL", "MSFT", "GOOG", "AMZN", "NVDA", "META", "TSLA", "SPY"]
