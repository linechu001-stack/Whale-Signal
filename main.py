# main.py
"""
Whale Signal Bot 主程序
Railway 部署版本
"""

import argparse
import sys
import os
from scheduler import WhaleSignalScheduler
from alert_bot import TelegramAlertBot
import config
import logging

# 配置日志
logging.basicConfig(
    level=config.LOG_LEVEL,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(config.LOG_FILE),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

def test_telegram():
    """測試 Telegram 連接"""
    logger.info("Testing Telegram connection...")
    bot = TelegramAlertBot()
    
    test_message = (
        "🧪 <b>Telegram 連接測試 - Railway</b>\n\n"
        "如果你看到這條訊息，表示 Telegram Bot 在 Railway 上運行正常！"
    )
    
    success = bot.send_message(test_message)
    
    if success:
        logger.info("✅ Telegram test successful!")
    else:
        logger.error("❌ Telegram test failed!")
    
    return success

def run_once():
    """手動執行一次分析"""
    logger.info("Running analysis once...")
    scheduler = WhaleSignalScheduler()
    
    # 先抓取數據
    scheduler.initial_fetch()
    
    # 執行分析
    results = scheduler.run_once()
    
    if results:
        logger.info(f"Analysis completed for {len(results)} symbols")
        for symbol, analysis in results.items():
            if analysis and analysis.get('main_signal'):
                direction = analysis['main_signal']['direction']
                logger.info(f"{symbol}: {direction}")
    else:
        logger.warning("No analysis results")
    
    return results

def start_scheduler(skip_initial: bool = False):
    """啟動調度器"""
    logger.info("Starting scheduler...")
    scheduler = WhaleSignalScheduler()
    scheduler.start(initial_fetch=not skip_initial)

def main():
    parser = argparse.ArgumentParser(
        description='Whale Signal Bot - 幣安巨鯨行為監控系統 (Railway)'
    )
    
    parser.add_argument(
        '--mode',
        choices=['test', 'once', 'start'],
        default='start',
        help='運行模式: test=測試Telegram, once=執行一次, start=啟動調度器'
    )
    
    parser.add_argument(
        '--skip-initial',
        action='store_true',
        help='啟動時跳過初始數據抓取'
    )
    
    args = parser.parse_args()
    
    logger.info("=" * 60)
    logger.info("Whale Signal Bot - 幣安巨鯨行為監控系統")
    logger.info("Railway 部署版本")
    logger.info("=" * 60)
    logger.info(f"Mode: {args.mode}")
    logger.info(f"Environment: {os.getenv('RAILWAY_ENVIRONMENT', 'development')}")
    logger.info(f"Symbols: {', '.join(config.SYMBOLS)}")
    logger.info(f"Timeframes: {', '.join(config.TIMEFRAMES.keys())}")
    logger.info("=" * 60)
    
    try:
        if args.mode == 'test':
            test_telegram()
        elif args.mode == 'once':
            run_once()
        elif args.mode == 'start':
            start_scheduler(skip_initial=args.skip_initial)
        
    except KeyboardInterrupt:
        logger.info("\nProgram interrupted by user")
        sys.exit(0)
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        sys.exit(1)

if __name__ == "__main__":
    main()