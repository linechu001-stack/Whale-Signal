# config.py
"""
配置文件 - 設定交易對、週期、API 金鑰等
Railway 環境變數配置
"""

import os

# Binance API 配置
BINANCE_API_KEY = os.getenv('BINANCE_API_KEY', "your_binance_api_key_here")
BINANCE_API_SECRET = os.getenv('BINANCE_API_SECRET', "your_binance_api_secret_here")
BINANCE_BASE_URL = os.getenv('BINANCE_BASE_URL', "https://fapi.binance.com")

# Telegram Bot 配置
TELEGRAM_BOT_TOKEN = os.getenv('TELEGRAM_BOT_TOKEN', "6421106655:AAG6luvu7JH-3xBrCTpqtFNhUA_xwNOD-oM")
TELEGRAM_CHAT_ID = os.getenv('TELEGRAM_CHAT_ID', "6241391718")

# 監控的交易對
SYMBOLS = [
    "BTCUSDT",
    "ETHUSDT", 
    "BNBUSDT",
    "SOLUSDT",
    "XRPUSDT"
]

# 時間週期配置（從小到大）
TIMEFRAMES = {
    "5m": {"interval": "5m", "weight": 1, "limit": 500},
    "15m": {"interval": "15m", "weight": 2, "limit": 500},
    "1h": {"interval": "1h", "weight": 3, "limit": 500},
    "4h": {"interval": "4h", "weight": 4, "limit": 500},
    "1d": {"interval": "1d", "weight": 5, "limit": 500}
}

# 短線週期（用於先行訊號）
SHORT_TERM_TIMEFRAMES = ["5m", "15m"]

# 長線週期（用於主要訊號）
LONG_TERM_TIMEFRAMES = ["1h", "4h", "1d"]

# 資料庫配置 - Railway 使用臨時存儲
DATABASE_PATH = os.getenv('DATABASE_PATH', "whale_signal.db")

# 更新間隔（秒）
UPDATE_INTERVAL = int(os.getenv('UPDATE_INTERVAL', '300'))

# WH/HC 計算參數
ZSCORE_WINDOW = 20

# 訊號判斷閾值
WH_THRESHOLD = 0.0
HC_THRESHOLD = 0.0

# 日誌配置
LOG_LEVEL = os.getenv('LOG_LEVEL', 'INFO')
LOG_FILE = os.getenv('LOG_FILE', 'whale_signal.log')