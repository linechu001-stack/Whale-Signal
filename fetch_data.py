# fetch_data.py
"""
數據抓取模組 - 從 Binance Futures API 獲取數據
修復API端點路徑
"""

import requests
import pandas as pd
import time
from typing import Optional, Dict
import config
import logging

logging.basicConfig(level=config.LOG_LEVEL)
logger = logging.getLogger(__name__)

class BinanceDataFetcher:
    def __init__(self):
        self.base_url = config.BINANCE_BASE_URL
        self.session = requests.Session()
    
    def _make_request(self, endpoint: str, params: Dict) -> Optional[list]:
        """發送 API 請求"""
        url = f"{self.base_url}{endpoint}"
        
        try:
            response = self.session.get(url, params=params, timeout=10)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            logger.error(f"API request failed: {endpoint}, params: {params}, error: {e}")
            if hasattr(e, 'response') and e.response is not None:
                logger.error(f"Response status: {e.response.status_code}, content: {e.response.text}")
            return None
    
    def fetch_open_interest_hist(self, symbol: str, period: str, limit: int = 500) -> Optional[pd.DataFrame]:
        """
        獲取未平倉量歷史數據
        修正端點路徑
        """
        endpoint = "/futures/data/openInterestHist"
        params = {
            "symbol": symbol,
            "period": period,
            "limit": limit
        }
        
        data = self._make_request(endpoint, params)
        
        if data and isinstance(data, list):
            df = pd.DataFrame(data)
            if not df.empty:
                df['timestamp'] = pd.to_numeric(df['timestamp'])
                df['sumOpenInterest'] = pd.to_numeric(df['sumOpenInterest'])
                df['sumOpenInterestValue'] = pd.to_numeric(df['sumOpenInterestValue'])
                return df
        
        logger.warning(f"No open interest data for {symbol} - {period}")
        return None
    
    def fetch_top_long_short_position_ratio(self, symbol: str, period: str, limit: int = 500) -> Optional[pd.DataFrame]:
        """
        獲取大戶持倉比
        修正端點路徑
        """
        endpoint = "/futures/data/topLongShortPositionRatio"
        params = {
            "symbol": symbol,
            "period": period,
            "limit": limit
        }
        
        data = self._make_request(endpoint, params)
        
        if data and isinstance(data, list):
            df = pd.DataFrame(data)
            if not df.empty:
                df['timestamp'] = pd.to_numeric(df['timestamp'])
                df['longShortRatio'] = pd.to_numeric(df['longShortRatio'])
                df['longAccount'] = pd.to_numeric(df['longAccount'])
                df['shortAccount'] = pd.to_numeric(df['shortAccount'])
                return df
        
        logger.warning(f"No position ratio data for {symbol} - {period}")
        return None
    
    def fetch_top_long_short_account_ratio(self, symbol: str, period: str, limit: int = 500) -> Optional[pd.DataFrame]:
        """
        獲取大戶帳戶多空比
        修正端點路徑
        """
        endpoint = "/futures/data/topLongShortAccountRatio"
        params = {
            "symbol": symbol,
            "period": period,
            "limit": limit
        }
        
        data = self._make_request(endpoint, params)
        
        if data and isinstance(data, list):
            df = pd.DataFrame(data)
            if not df.empty:
                df['timestamp'] = pd.to_numeric(df['timestamp'])
                df['longShortRatio'] = pd.to_numeric(df['longShortRatio'])
                df['longAccount'] = pd.to_numeric(df['longAccount'])
                df['shortAccount'] = pd.to_numeric(df['shortAccount'])
                return df
        
        logger.warning(f"No account ratio data for {symbol} - {period}")
        return None
    
    def fetch_taker_long_short_ratio(self, symbol: str, period: str, limit: int = 500) -> Optional[pd.DataFrame]:
        """
        獲取成交多空比
        修正端點路徑
        """
        endpoint = "/futures/data/takerlongshortRatio"
        params = {
            "symbol": symbol,
            "period": period,
            "limit": limit
        }
        
        data = self._make_request(endpoint, params)
        
        if data and isinstance(data, list):
            df = pd.DataFrame(data)
            if not df.empty:
                df['timestamp'] = pd.to_numeric(df['timestamp'])
                df['buySellRatio'] = pd.to_numeric(df['buySellRatio'])
                df['buyVol'] = pd.to_numeric(df['buyVol'])
                df['sellVol'] = pd.to_numeric(df['sellVol'])
                return df
        
        logger.warning(f"No taker long/short ratio data for {symbol} - {period}")
        return None
    
    def fetch_all_data_for_symbol(self, symbol: str, timeframe: str) -> Dict[str, pd.DataFrame]:
        """獲取特定交易對和週期的所有數據"""
        period = config.TIMEFRAMES[timeframe]['interval']
        limit = min(config.TIMEFRAMES[timeframe]['limit'], 500)  # Binance API限制最大500
        
        logger.info(f"Fetching data for {symbol} - {timeframe} (period: {period}, limit: {limit})")
        
        data = {}
        
        # 獲取未平倉量
        oi_data = self.fetch_open_interest_hist(symbol, period, limit)
        if oi_data is not None and not oi_data.empty:
            data['open_interest'] = oi_data
            logger.info(f"Open interest data fetched for {symbol} - {timeframe}: {len(oi_data)} records")
            time.sleep(0.2)  # 避免 API 限制
        else:
            logger.warning(f"No open interest data for {symbol} - {timeframe}")
        
        # 獲取持倉比
        position_data = self.fetch_top_long_short_position_ratio(symbol, period, limit)
        if position_data is not None and not position_data.empty:
            data['position_ratio'] = position_data
            logger.info(f"Position ratio data fetched for {symbol} - {timeframe}: {len(position_data)} records")
            time.sleep(0.2)
        else:
            logger.warning(f"No position ratio data for {symbol} - {timeframe}")
        
        # 獲取帳戶比
        account_data = self.fetch_top_long_short_account_ratio(symbol, period, limit)
        if account_data is not None and not account_data.empty:
            data['account_ratio'] = account_data
            logger.info(f"Account ratio data fetched for {symbol} - {timeframe}: {len(account_data)} records")
            time.sleep(0.2)
        else:
            logger.warning(f"No account ratio data for {symbol} - {timeframe}")
        
        return data
    
    def fetch_all_symbols_all_timeframes(self) -> Dict[str, Dict[str, Dict[str, pd.DataFrame]]]:
        """獲取所有配置的交易對和週期數據"""
        all_data = {}
        
        for symbol in config.SYMBOLS:
            all_data[symbol] = {}
            
            for timeframe in config.TIMEFRAMES.keys():
                try:
                    all_data[symbol][timeframe] = self.fetch_all_data_for_symbol(symbol, timeframe)
                    logger.info(f"Successfully fetched {symbol} - {timeframe}")
                except Exception as e:
                    logger.error(f"Error fetching {symbol} - {timeframe}: {e}")
                    all_data[symbol][timeframe] = {}
                
                time.sleep(1)  # 避免請求過快
        
        return all_data