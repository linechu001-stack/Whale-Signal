# scheduler.py
"""
任務調度器 - 定時執行數據更新和訊號分析
"""

import time
import schedule
from datetime import datetime
from typing import Dict, Optional
import config
from fetch_data import BinanceDataFetcher
from compute_indicator import IndicatorCalculator
from multi_tf_analyzer import MultiTimeframeAnalyzer
from alert_bot import TelegramAlertBot
from database import DatabaseManager
import logging

logging.basicConfig(
    level=config.LOG_LEVEL,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(config.LOG_FILE),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class WhaleSignalScheduler:
    def __init__(self):
        self.fetcher = BinanceDataFetcher()
        self.calculator = IndicatorCalculator()
        self.analyzer = MultiTimeframeAnalyzer()
        self.alert_bot = TelegramAlertBot()
        self.db = DatabaseManager()
        
        # 儲存上一次的分析結果
        self.previous_analyses = {}
    
    def fetch_and_store_data(self, symbol: str, timeframe: str) -> bool:
        """抓取並儲存數據"""
        try:
            logger.info(f"Fetching data for {symbol} - {timeframe}")
            
            data = self.fetcher.fetch_all_data_for_symbol(symbol, timeframe)
            
            if not data:
                logger.warning(f"No data fetched for {symbol} - {timeframe}")
                return False
            
            # 儲存到資料庫
            if 'open_interest' in data and data['open_interest'] is not None:
                self.db.save_open_interest(symbol, timeframe, data['open_interest'])
            
            if 'position_ratio' in data and data['position_ratio'] is not None:
                self.db.save_position_ratio(symbol, timeframe, data['position_ratio'])
            
            if 'account_ratio' in data and data['account_ratio'] is not None:
                self.db.save_account_ratio(symbol, timeframe, data['account_ratio'])
            
            logger.info(f"Data saved for {symbol} - {timeframe}")
            return True
            
        except Exception as e:
            logger.error(f"Error fetching data for {symbol} - {timeframe}: {e}")
            return False
    
    def calculate_and_store_indicators(self, symbol: str, timeframe: str) -> Optional[Dict]:
        """計算並儲存指標"""
        try:
            logger.info(f"Calculating indicators for {symbol} - {timeframe}")
            
            # 從資料庫獲取數據
            oi_data = self.db.get_open_interest(symbol, timeframe, limit=100)
            position_data = self.db.get_position_ratio(symbol, timeframe, limit=100)
            account_data = self.db.get_account_ratio(symbol, timeframe, limit=100)
            
            if oi_data.empty:
                logger.warning(f"No OI data for {symbol} - {timeframe}")
                return None
            
            # 組織數據
            data = {
                'open_interest': oi_data,
                'position_ratio': position_data if not position_data.empty else None,
                'account_ratio': account_data if not account_data.empty else None
            }
            
            # 計算指標
            indicators = self.calculator.calculate_indicators_for_data(data)
            
            if indicators:
                # 儲存到資料庫
                self.db.save_indicators(
                    symbol=symbol,
                    timeframe=timeframe,
                    timestamp=indicators['timestamp'],
                    wh=indicators['wh'],
                    hc=indicators['hc'],
                    delta_oi=indicators['delta_oi'],
                    delta_vol=indicators['delta_vol'],
                    delta_position_ratio=indicators['delta_position_ratio'],
                    delta_account_ratio=indicators['delta_account_ratio']
                )
                
                logger.info(f"Indicators calculated for {symbol} - {timeframe}: "
                          f"WH={indicators['wh']:.2f}, HC={indicators['hc']:.2f}")
                
                return indicators
            
            return None
            
        except Exception as e:
            logger.error(f"Error calculating indicators for {symbol} - {timeframe}: {e}")
            return None
    
    def process_symbol(self, symbol: str) -> Optional[Dict]:
        """處理單個交易對的所有週期"""
        try:
            logger.info(f"Processing {symbol}")
            
            all_indicators = {}
            
            # 處理每個週期
            for timeframe in config.TIMEFRAMES.keys():
                # 抓取數據
                success = self.fetch_and_store_data(symbol, timeframe)
                
                if success:
                    # 計算指標
                    indicators = self.calculate_and_store_indicators(symbol, timeframe)
                    
                    if indicators:
                        all_indicators[timeframe] = indicators
                
                # 避免請求過快
                time.sleep(1)
            
            if not all_indicators:
                logger.warning(f"No indicators calculated for {symbol}")
                return None
            
            # 多週期分析
            analysis = self.analyzer.analyze_symbol(symbol, all_indicators)
            
            return analysis
            
        except Exception as e:
            logger.error(f"Error processing {symbol}: {e}")
            return None
    
    def process_all_symbols(self) -> Dict[str, Dict]:
        """處理所有交易對"""
        logger.info("=" * 50)
        logger.info("Starting scheduled task")
        logger.info("=" * 50)
        
        all_analyses = {}
        alerts_to_send = []
        
        for symbol in config.SYMBOLS:
            try:
                analysis = self.process_symbol(symbol)
                
                if analysis:
                    all_analyses[symbol] = analysis
                    
                    # 判斷是否發送警報
                    previous_analysis = self.previous_analyses.get(symbol)
                    
                    if self.analyzer.should_send_alert(analysis, previous_analysis):
                        alerts_to_send.append(analysis)
                        logger.info(f"Alert triggered for {symbol}")
                    
                    # 更新歷史記錄
                    self.previous_analyses[symbol] = analysis
                
                # 避免請求過快
                time.sleep(2)
                
            except Exception as e:
                logger.error(f"Error in main loop for {symbol}: {e}")
        
        # 發送警報
        if alerts_to_send:
            logger.info(f"Sending {len(alerts_to_send)} alerts")
            self.alert_bot.send_multiple_alerts(alerts_to_send)
        else:
            logger.info("No alerts to send")
        
        # 發送摘要（可選）
        # self.alert_bot.send_summary(all_analyses)
        
        logger.info("=" * 50)
        logger.info("Scheduled task completed")
        logger.info("=" * 50)
        
        return all_analyses
    
    def initial_fetch(self):
        """初始化抓取 - 獲取歷史數據"""
        logger.info("Performing initial data fetch...")
        
        for symbol in config.SYMBOLS:
            logger.info(f"Initial fetch for {symbol}")
            
            for timeframe in config.TIMEFRAMES.keys():
                self.fetch_and_store_data(symbol, timeframe)
                time.sleep(1)
            
            time.sleep(2)
        
        logger.info("Initial fetch completed")
    
    def run_once(self):
        """手動執行一次"""
        return self.process_all_symbols()
    
    def start(self, initial_fetch: bool = True):
        """啟動調度器"""
        logger.info("Starting Whale Signal Bot Scheduler")
        logger.info(f"Monitoring symbols: {', '.join(config.SYMBOLS)}")
        logger.info(f"Update interval: {config.UPDATE_INTERVAL} seconds")
        
        # 初始化抓取
        if initial_fetch:
            self.initial_fetch()
        
        # 設定定時任務
        schedule.every(config.UPDATE_INTERVAL).seconds.do(self.process_all_symbols)
        
        # 啟動訊息
        startup_message = (
            f"🤖 <b>Whale Signal Bot 已啟動</b>\n\n"
            f"<b>監控交易對:</b> {', '.join(config.SYMBOLS)}\n"
            f"<b>更新間隔:</b> {config.UPDATE_INTERVAL} 秒\n"
            f"<b>啟動時間:</b> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
        )
        self.alert_bot.send_message(startup_message)
        
        # 運行調度器
        logger.info("Scheduler started, waiting for next task...")
        
        try:
            while True:
                schedule.run_pending()
                time.sleep(1)
        except KeyboardInterrupt:
            logger.info("Scheduler stopped by user")
            shutdown_