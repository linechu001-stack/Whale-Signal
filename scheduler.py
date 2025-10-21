# scheduler.py
"""
任務調度器 - 定時執行數據更新和訊號分析
Railway 部署版本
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
        # 記錄極端行情狀態
        self.extreme_market_sent = {}
        # 記錄上次市場概覽發送時間
        self.last_market_overview_hour = -1
    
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
        """計算並儲存指標，包含完整趨勢分析"""
        try:
            logger.info(f"Calculating indicators for {symbol} - {timeframe}")
            
            # 從資料庫獲取完整歷史數據（288條）
            oi_data = self.db.get_open_interest(symbol, timeframe, limit=288)
            position_data = self.db.get_position_ratio(symbol, timeframe, limit=288)
            account_data = self.db.get_account_ratio(symbol, timeframe, limit=288)
            
            if oi_data.empty:
                logger.warning(f"No OI data for {symbol} - {timeframe}")
                return None
            
            # 組織數據
            data = {
                'open_interest': oi_data,
                'position_ratio': position_data if not position_data.empty else None,
                'account_ratio': account_data if not account_data.empty else None
            }
            
            # 計算當前指標
            indicators = self.calculator.calculate_indicators_for_data(data)
            
            if indicators:
                # 計算完整的 WH 和 HC 序列用於趨勢分析
                wh_series, _, _ = self.calculator.calculate_wh(oi_data)
                hc_series, _, _ = self.calculator.calculate_hc(
                    position_data if not position_data.empty else None,
                    account_data if not account_data.empty else None
                )
                
                # 進行完整趨勢分析
                trend_direction, trend_description, trend_analysis = self.calculator.interpret_signal_with_comprehensive_trend(
                    symbol, timeframe, wh_series, hc_series, indicators['wh'], indicators['hc']
                )
                
                # 將趨勢分析結果添加到指標中
                indicators['trend_direction'] = trend_direction
                indicators['trend_description'] = trend_description
                indicators['trend_analysis'] = trend_analysis
                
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
                          f"WH={indicators['wh']:.2f}, HC={indicators['hc']:.2f}, Trend={trend_direction}")
                
                return indicators
            
            return None
            
        except Exception as e:
            logger.error(f"Error calculating indicators for {symbol} - {timeframe}: {e}")
            import traceback
            logger.error(traceback.format_exc())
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
                    # 計算指標（包含趨勢分析）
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
        extreme_alerts_to_send = []
        
        for symbol in config.SYMBOLS:
            try:
                analysis = self.process_symbol(symbol)
                
                if analysis:
                    all_analyses[symbol] = analysis
                    
                    # 檢查是否為極端行情
                    main_signal = analysis.get('main_signal', {})
                    trend_analysis = main_signal.get('trend_analysis', {})
                    is_extreme = trend_analysis.get('is_extreme_market', False)
                    
                    # 判斷是否發送警報
                    previous_analysis = self.previous_analyses.get(symbol)
                    
                    should_alert = self.analyzer.should_send_alert(analysis, previous_analysis)
                    
                    if should_alert:
                        if is_extreme:
                            # 檢查是否已經發送過極端警報
                            if not self.extreme_market_sent.get(symbol):
                                extreme_alerts_to_send.append(analysis)
                                self.extreme_market_sent[symbol] = True
                                logger.info(f"Extreme alert triggered for {symbol}")
                            else:
                                alerts_to_send.append(analysis)
                                logger.info(f"Alert triggered for {symbol} (extreme market ongoing)")
                        else:
                            alerts_to_send.append(analysis)
                            logger.info(f"Alert triggered for {symbol}")
                    
                    # 重置極端市場標記（如果不是極端市場）
                    if not is_extreme:
                        self.extreme_market_sent[symbol] = False
                    
                    # 更新歷史記錄
                    self.previous_analyses[symbol] = analysis
                
                # 避免請求過快
                time.sleep(2)
                
            except Exception as e:
                logger.error(f"Error in main loop for {symbol}: {e}")
        
        # 優先發送極端警報
        if extreme_alerts_to_send:
            logger.info(f"Sending {len(extreme_alerts_to_send)} extreme alerts")
            self.alert_bot.send_multiple_alerts(extreme_alerts_to_send)
        
        # 發送普通警報
        if alerts_to_send:
            logger.info(f"Sending {len(alerts_to_send)} normal alerts")
            self.alert_bot.send_multiple_alerts(alerts_to_send)
        else:
            logger.info("No alerts to send")
        
        # 每小時發送一次市場概覽
        current_hour = datetime.now().hour
        if current_hour != self.last_market_overview_hour:
            logger.info("Sending hourly market overview")
            if self.alert_bot.send_market_overview(all_analyses):
                self.last_market_overview_hour = current_hour
        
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
            f"🤖 <b>Whale Signal Bot 已啟動 - Railway</b>\n\n"
            f"<b>監控交易對:</b> {', '.join(config.SYMBOLS)}\n"
            f"<b>更新間隔:</b> {config.UPDATE_INTERVAL} 秒\n"
            f"<b>環境:</b> {os.getenv('RAILWAY_ENVIRONMENT', 'development')}\n"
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
            shutdown_message = (
                f"🛑 <b>Whale Signal Bot 已停止</b>\n\n"
                f"<b>停止時間:</b> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
            )
            self.alert_bot.send_message(shutdown_message)
        except Exception as e:
            logger.error(f"Scheduler error: {e}")
            error_message = (
                f"❌ <b>Whale Signal Bot 發生錯誤</b>\n\n"
                f"<b>錯誤:</b> {str(e)}\n"
                f"<b>時間:</b> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
            )
            self.alert_bot.send_message(error_message)

if __name__ == "__main__":
    scheduler = WhaleSignalScheduler()
    scheduler.start()