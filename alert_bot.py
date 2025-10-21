# alert_bot.py
"""
Telegram 警報機器人 - 發送訊號通知
使用完整趨勢分析，優化訊息顯示
"""

import requests
from datetime import datetime
from typing import Dict, List, Optional
import config
from compute_indicator import IndicatorCalculator
import logging

logging.basicConfig(level=config.LOG_LEVEL)
logger = logging.getLogger(__name__)

class TelegramAlertBot:
    def __init__(self):
        self.bot_token = config.TELEGRAM_BOT_TOKEN
        self.chat_id = config.TELEGRAM_CHAT_ID
        self.base_url = f"https://api.telegram.org/bot{self.bot_token}"
        self.calculator = IndicatorCalculator()
    
    def send_message(self, text: str, parse_mode: str = "HTML") -> bool:
        """發送 Telegram 訊息"""
        url = f"{self.base_url}/sendMessage"
        
        payload = {
            "chat_id": self.chat_id,
            "text": text,
            "parse_mode": parse_mode,
            "disable_web_page_preview": True
        }
        
        try:
            response = requests.post(url, json=payload, timeout=10)
            response.raise_for_status()
            logger.info("Message sent successfully")
            return True
        except requests.exceptions.RequestException as e:
            logger.error(f"Failed to send message: {e}")
            return False
    
    def format_timestamp(self, timestamp: int) -> str:
        """格式化時間戳"""
        dt = datetime.fromtimestamp(timestamp / 1000)
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    
    def format_value(self, value: float) -> str:
        """格式化數值，保留兩位小數"""
        return f"{value:+.2f}"
    
    def get_direction_emoji(self, direction: str) -> str:
        """根據方向獲取 emoji"""
        emoji_map = {
            "多頭進場": "🟢🚀",
            "多頭持倉": "🟢📈", 
            "多頭平倉": "🟠💰",
            "空頭進場": "🔴🚀",
            "空頭持倉": "🔴📉",
            "空頭平倉": "🟡💰",
            "中性": "⚪",
            "市場整理": "⚪⏸️"
        }
        # 查找匹配的emoji，支持部分匹配
        for key, emoji in emoji_map.items():
            if key in direction:
                return emoji
        return "⚪"
    
    def get_trend_emoji(self, trend: str) -> str:
        """根據趨勢強度獲取 emoji"""
        trend_emoji_map = {
            "強力上升": "📈🔥",
            "溫和上升": "📈↑",
            "微弱上升": "📈↗️",
            "強力下降": "📉🔥", 
            "溫和下降": "📉↓",
            "微弱下降": "📉↘️",
            "橫向整理": "➡️",
            "數據不足": "❓",
            "計算錯誤": "❌"
        }
        return trend_emoji_map.get(trend, "➡️")
    
    def get_strength_emoji(self, strength_text: str) -> str:
        """根據強度文字獲取 emoji"""
        strength_map = {
            "極強": "🔥",
            "強": "💪", 
            "中等": "👍",
            "弱": "👌",
            "極弱": "😐"
        }
        return strength_map.get(strength_text, "😐")
    
    def create_signal_card(self, analysis: Dict) -> str:
        """創建訊號卡片式訊息 - 主要顯示格式"""
        symbol = analysis['symbol']
        main_signal = analysis['main_signal']
        short_signals = analysis.get('short_signals', [])
        resonance = analysis.get('resonance', {})
        leading_signal = analysis.get('leading_signal')
        
        if not main_signal:
            return ""
        
        direction = main_signal['direction']
        description = main_signal['description']
        primary_tf = main_signal['primary_timeframe']
        primary_wh = main_signal['primary_wh']
        primary_hc = main_signal['primary_hc']
        trend_analysis = main_signal.get('trend_analysis', {})
        
        emoji = self.get_direction_emoji(direction)
        wh_arrow = self.calculator.get_direction_arrow(primary_wh)
        hc_arrow = self.calculator.get_direction_arrow(primary_hc)
        
        # 獲取訊號強度
        from multi_tf_analyzer import MultiTimeframeAnalyzer
        analyzer = MultiTimeframeAnalyzer()
        strength_text = analyzer.get_signal_strength(trend_analysis)
        strength_emoji = self.get_strength_emoji(strength_text.split()[-1] if ' ' in strength_text else strength_text)
        
        # 檢查極端市場
        is_extreme = trend_analysis.get('is_extreme_market', False)
        extreme_warning = " ⚠️<u>極端行情</u>" if is_extreme else ""
        
        # 開始構建訊息
        message = f"🎯 <b>巨鯨訊號追蹤 - {symbol}</b>{extreme_warning}\n"
        message += "─" * 30 + "\n\n"
        
        # 主要訊號區塊
        message += f"<b>📊 主要訊號 ({primary_tf.upper()})</b>\n"
        message += f"  方向: {emoji} <b>{direction}</b>\n"
        message += f"  強度: {strength_emoji} {strength_text}\n"
        message += f"  WH: <code>{self.format_value(primary_wh)}</code> {wh_arrow}\n"
        message += f"  HC: <code>{self.format_value(primary_hc)}</code> {hc_arrow}\n\n"
        
        # 趨勢分析摘要
        if trend_analysis:
            message += f"<b>📈 趨勢分析</b>\n"
            
            # 長期趨勢
            wh_long_trend = trend_analysis.get('wh_long_trend', 'N/A')
            hc_long_trend = trend_analysis.get('hc_long_trend', 'N/A')
            wh_trend_emoji = self.get_trend_emoji(wh_long_trend)
            hc_trend_emoji = self.get_trend_emoji(hc_long_trend)
            
            message += f"  長期: WH{wh_trend_emoji} HC{hc_trend_emoji}\n"
            
            # 動能
            wh_momentum = trend_analysis.get('wh_momentum', 'N/A')
            hc_momentum = trend_analysis.get('hc_momentum', 'N/A')
            message += f"  動能: WH{wh_momentum} HC{hc_momentum}\n"
            
            # 波動性
            volatility = trend_analysis.get('wh_volatility', 'N/A')
            message += f"  波動: {volatility}\n\n"
        
        # 共振信息
        if resonance.get('has_resonance'):
            resonance_count = resonance['resonance_count']
            resonance_strength = resonance.get('resonance_strength', 0)
            timeframes = ', '.join([tf.upper() for tf in resonance['resonance_timeframes']])
            
            message += f"<b>🎵 多週期共振</b>\n"
            message += f"  週期數: {resonance_count}個\n"
            message += f"  共振強度: {resonance_strength:.1f}\n"
            message += f"  週期: {timeframes}\n\n"
        
        # 先行信號
        if leading_signal and leading_signal.get('is_extreme'):
            leading_tf = leading_signal['timeframe']
            leading_direction = leading_signal['direction']
            leading_emoji = self.get_direction_emoji(leading_direction)
            
            message += f"<b>⚡ 先行信號 ({leading_tf.upper()})</b>\n"
            message += f"  {leading_emoji} {leading_direction}\n"
            message += f"  ⚠️ 小週期極端訊號\n\n"
        
        # 短線趨勢
        if short_signals:
            message += f"<b>🕒 短線趨勢</b>\n"
            for signal in short_signals[:2]:  # 只顯示前2個
                tf = signal['timeframe']
                direction = signal['direction']
                trend_analysis = signal.get('trend_analysis', {})
                short_trend = trend_analysis.get('wh_short_trend', 'N/A')
                emoji = self.get_direction_emoji(direction)
                
                message += f"  {tf.upper()}: {emoji} {direction}\n"
        
        # 操作建議
        message += f"\n<b>💡 操作建議</b>\n"
        message += f"  {description}\n"
        
        # 底部信息
        timestamp = analysis['timestamp']
        data_points = trend_analysis.get('data_points', 0)
        message += f"\n<code>⏰ {self.format_timestamp(timestamp)}</code>\n"
        message += f"<code>📊 基於 {data_points} 個數據點分析</code>"
        
        return message
    
    def create_quick_signal(self, analysis: Dict) -> str:
        """創建快速訊號訊息 - 用於簡要提醒"""
        symbol = analysis['symbol']
        main_signal = analysis['main_signal']
        
        if not main_signal:
            return ""
        
        direction = main_signal['direction']
        primary_wh = main_signal['primary_wh']
        primary_hc = main_signal['primary_hc']
        trend_analysis = main_signal.get('trend_analysis', {})
        
        emoji = self.get_direction_emoji(direction)
        wh_arrow = self.calculator.get_direction_arrow(primary_wh)
        hc_arrow = self.calculator.get_direction_arrow(primary_hc)
        
        # 檢查極端市場
        is_extreme = trend_analysis.get('is_extreme_market', False)
        extreme_flag = " 🔥" if is_extreme else ""
        
        message = f"{emoji} <b>{symbol}</b>{extreme_flag}\n"
        message += f"方向: <b>{direction}</b>\n"
        message += f"WH: {self.format_value(primary_wh)} {wh_arrow}\n"
        message += f"HC: {self.format_value(primary_hc)} {hc_arrow}\n"
        
        # 如果有共振，顯示共振信息
        resonance = analysis.get('resonance', {})
        if resonance.get('has_resonance'):
            resonance_count = resonance['resonance_count']
            message += f"共振: {resonance_count}週期 ✅\n"
        
        return message
    
    def create_extreme_alert(self, analysis: Dict) -> str:
        """創建極端行情警報"""
        symbol = analysis['symbol']
        main_signal = analysis['main_signal']
        
        if not main_signal:
            return ""
        
        direction = main_signal['direction']
        primary_wh = main_signal['primary_wh']
        primary_hc = main_signal['primary_hc']
        trend_analysis = main_signal.get('trend_analysis', {})
        
        emoji = self.get_direction_emoji(direction)
        wh_arrow = self.calculator.get_direction_arrow(primary_wh)
        hc_arrow = self.calculator.get_direction_arrow(primary_hc)
        
        message = f"🚨 <b>極端行情警報 - {symbol}</b> 🚨\n"
        message += "─" * 35 + "\n\n"
        
        message += f"<b>{emoji} {direction}</b>\n\n"
        message += f"WH: <code>{self.format_value(primary_wh)}</code> {wh_arrow}\n"
        message += f"HC: <code>{self.format_value(primary_hc)}</code> {hc_arrow}\n\n"
        
        # 極端市場特徵
        message += f"<b>📊 極端市場特徵:</b>\n"
        
        volatility = trend_analysis.get('wh_volatility', 'N/A')
        momentum = trend_analysis.get('wh_momentum', 'N/A')
        trend_strength = trend_analysis.get('trend_strength', 0)
        
        message += f"  • 波動性: {volatility}\n"
        message += f"  • 動能: {momentum}\n"
        message += f"  • 趨勢強度: {trend_strength:.1f}/10\n"
        
        # 操作建議
        message += f"\n<b>⚠️ 風險提示:</b>\n"
        message += f"  • 市場波動劇烈，注意風險控制\n"
        message += f"  • 建議縮小倉位，嚴格止損\n"
        message += f"  • 避免追高殺低，等待穩定信號\n"
        
        timestamp = analysis['timestamp']
        message += f"\n<code>⏰ {self.format_timestamp(timestamp)}</code>"
        
        return message
    
    def create_multi_symbol_summary(self, all_analyses: Dict[str, Dict]) -> str:
        """創建多交易對摘要"""
        if not all_analyses:
            return ""
        
        message = "📊 <b>巨鯨訊號市場摘要</b>\n"
        message += "─" * 25 + "\n\n"
        
        # 分類統計
        categories = {
            "🟢 多頭": [],
            "🔴 空頭": [], 
            "🟡 平倉": [],
            "⚪ 中性": []
        }
        
        extreme_symbols = []
        
        for symbol, analysis in all_analyses.items():
            if not analysis or not analysis.get('main_signal'):
                continue
            
            main_signal = analysis['main_signal']
            direction = main_signal['direction']
            trend_analysis = main_signal.get('trend_analysis', {})
            emoji = self.get_direction_emoji(direction)
            
            # 檢查極端市場
            is_extreme = trend_analysis.get('is_extreme_market', False)
            extreme_flag = " 🔥" if is_extreme else ""
            
            symbol_display = f"{emoji} {symbol}{extreme_flag}"
            
            # 分類
            if "多頭" in direction:
                categories["🟢 多頭"].append(symbol_display)
            elif "空頭" in direction:
                categories["🔴 空頭"].append(symbol_display)
            elif "平倉" in direction:
                categories["🟡 平倉"].append(symbol_display)
            else:
                categories["⚪ 中性"].append(symbol_display)
            
            if is_extreme:
                extreme_symbols.append(symbol)
        
        # 顯示各分類
        for category, symbols in categories.items():
            if symbols:
                message += f"<b>{category}:</b> {', '.join(symbols)}\n\n"
        
        # 極端市場警告
        if extreme_symbols:
            message += f"⚠️ <b>極端行情:</b> {', '.join(extreme_symbols)}\n\n"
        
        # 統計信息
        total_symbols = len(all_analyses)
        analyzed_symbols = len([a for a in all_analyses.values() if a and a.get('main_signal')])
        
        message += f"<code>📈 監控 {total_symbols} 個交易對，成功分析 {analyzed_symbols} 個</code>\n"
        message += f"<code>⏰ 更新時間: {datetime.now().strftime('%H:%M:%S')}</code>"
        
        return message
    
    def send_analysis_alert(self, analysis: Dict, alert_type: str = "standard") -> bool:
        """發送分析警報"""
        if not analysis:
            return False
        
        try:
            # 根據警報類型選擇訊息格式
            if alert_type == "extreme":
                message = self.create_extreme_alert(analysis)
            elif alert_type == "quick":
                message = self.create_quick_signal(analysis)
            else:  # standard
                message = self.create_signal_card(analysis)
            
            if message:
                return self.send_message(message)
            
            return False
            
        except Exception as e:
            logger.error(f"Error creating alert message: {e}")
            return False
    
    def send_multiple_alerts(self, analyses: List[Dict]) -> int:
        """發送多個警報"""
        success_count = 0
        
        for analysis in analyses:
            # 檢查是否為極端行情
            main_signal = analysis.get('main_signal', {})
            trend_analysis = main_signal.get('trend_analysis', {})
            is_extreme = trend_analysis.get('is_extreme_market', False)
            
            # 選擇警報類型
            alert_type = "extreme" if is_extreme else "standard"
            
            if self.send_analysis_alert(analysis, alert_type):
                success_count += 1
                # 避免發送過快
                import time
                time.sleep(1)
        
        return success_count
    
    def send_daily_summary(self, all_analyses: Dict[str, Dict]) -> bool:
        """發送每日摘要"""
        message = self.create_multi_symbol_summary(all_analyses)
        if message:
            return self.send_message(message)
        return False
    
    def send_market_overview(self, all_analyses: Dict[str, Dict]) -> bool:
        """發送市場概覽（簡潔版）"""
        if not all_analyses:
            return False
        
        message = "🌊 <b>市場概覽</b>\n"
        message += "─" * 15 + "\n\n"
        
        bullish_count = 0
        bearish_count = 0
        neutral_count = 0
        extreme_count = 0
        
        for symbol, analysis in all_analyses.items():
            if not analysis or not analysis.get('main_signal'):
                continue
            
            direction = analysis['main_signal']['direction']
            trend_analysis = analysis['main_signal'].get('trend_analysis', {})
            
            if "多頭" in direction:
                bullish_count += 1
            elif "空頭" in direction:
                bearish_count += 1
            else:
                neutral_count += 1
            
            if trend_analysis.get('is_extreme_market', False):
                extreme_count += 1
        
        total = bullish_count + bearish_count + neutral_count
        
        if total > 0:
            message += f"🟢 多頭: {bullish_count}/{total}\n"
            message += f"🔴 空頭: {bearish_count}/{total}\n" 
            message += f"⚪ 中性: {neutral_count}/{total}\n\n"
            
            if extreme_count > 0:
                message += f"⚠️ 極端行情: {extreme_count} 個交易對\n"
            
            # 市場情緒
            if bullish_count > bearish_count * 1.5:
                sentiment = "📈 偏多"
            elif bearish_count > bullish_count * 1.5:
                sentiment = "📉 偏空"
            else:
                sentiment = "⚖️ 平衡"
            
            message += f"\n<b>市場情緒: {sentiment}</b>"
        
        message += f"\n<code>⏰ {datetime.now().strftime('%H:%M:%S')}</code>"
        
        return self.send_message(message)