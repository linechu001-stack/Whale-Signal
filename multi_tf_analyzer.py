# multi_tf_analyzer.py
"""
多週期分析模組 - 綜合分析多個時間週期的訊號
使用完整趨勢分析，增強大小週期配合
已將1h周期加入長線分析
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Tuple, Optional
from datetime import datetime
import config
from compute_indicator import IndicatorCalculator
import logging

logging.basicConfig(level=config.LOG_LEVEL)
logger = logging.getLogger(__name__)

class MultiTimeframeAnalyzer:
    def __init__(self):
        self.calculator = IndicatorCalculator()
    
    def calculate_weighted_signal(self, indicators: Dict[str, dict]) -> Tuple[float, float]:
        """
        計算加權平均的 WH 和 HC
        使用趨勢分析結果進行加權，特別關注小週期先行信號
        """
        total_weight = 0
        weighted_wh = 0
        weighted_hc = 0
        
        # 優先考慮小週期的權重
        timeframe_weights = {
            "5m": 1.2,   # 小週期權重更高，捕捉先行信號
            "15m": 1.1,
            "1h": 1.0,   # 1h作為中線週期，基礎權重
            "4h": 0.9,   # 大週期權重稍低，避免滯後
            "1d": 0.8
        }
        
        for timeframe, data in indicators.items():
            if timeframe in timeframe_weights:
                # 基礎權重
                base_weight = timeframe_weights[timeframe]
                
                # 根據趨勢強度調整權重
                trend_analysis = data.get('trend_analysis', {})
                trend_strength = self._get_trend_strength(trend_analysis)
                
                # 小週期在趨勢強時權重更高
                if timeframe in ["5m", "15m"] and trend_strength > 1.5:
                    base_weight *= 1.3
                
                # 調整後的權重
                adjusted_weight = base_weight * trend_strength
                
                weighted_wh += data['wh'] * adjusted_weight
                weighted_hc += data['hc'] * adjusted_weight
                total_weight += adjusted_weight
        
        if total_weight > 0:
            weighted_wh /= total_weight
            weighted_hc /= total_weight
        
        return weighted_wh, weighted_hc
    
    def _get_trend_strength(self, trend_analysis: Dict) -> float:
        """根據趨勢分析結果獲取趨勢強度"""
        if not trend_analysis:
            return 1.0
        
        # 基礎強度
        strength = 1.0
        
        # 根據長期趨勢調整
        wh_trend = trend_analysis.get('wh_long_trend', '')
        hc_trend = trend_analysis.get('hc_long_trend', '')
        
        if '強力' in wh_trend or '強力' in hc_trend:
            strength *= 1.5
        elif '溫和' in wh_trend or '溫和' in hc_trend:
            strength *= 1.2
        elif '微弱' in wh_trend or '微弱' in hc_trend:
            strength *= 0.8
        
        # 根據動能調整
        wh_momentum = trend_analysis.get('wh_momentum', '')
        hc_momentum = trend_analysis.get('hc_momentum', '')
        
        if '極強' in wh_momentum or '極強' in hc_momentum:
            strength *= 1.4
        elif '強勁' in wh_momentum or '強勁' in hc_momentum:
            strength *= 1.2
        elif '中等' in wh_momentum or '中等' in hc_momentum:
            strength *= 1.0
        elif '微弱' in wh_momentum or '微弱' in hc_momentum:
            strength *= 0.8
        
        # 極端市場情況下加強信號
        if trend_analysis.get('is_extreme_market', False):
            strength *= 1.5
        
        return max(0.5, min(2.0, strength))  # 限制在0.5-2.0範圍內
    
    def get_leading_signal_from_short_timeframes(self, indicators: Dict[str, dict]) -> Optional[Dict]:
        """
        從小週期獲取先行信號
        用於捕捉早期趨勢變化
        """
        short_term_indicators = {
            tf: indicators[tf] 
            for tf in config.SHORT_TERM_TIMEFRAMES 
            if tf in indicators
        }
        
        if not short_term_indicators:
            return None
        
        leading_signals = []
        
        for tf, data in short_term_indicators.items():
            trend_direction = data.get('trend_direction', '')
            trend_analysis = data.get('trend_analysis', {})
            wh = data['wh']
            hc = data['hc']
            
            # 檢查小週期是否有強烈信號
            signal_strength = self._calculate_signal_strength(trend_analysis)
            is_extreme = trend_analysis.get('is_extreme_market', False)
            
            # 小週期強烈信號條件
            if (signal_strength > 3.0 or is_extreme) and trend_direction != "中性":
                leading_signals.append({
                    'timeframe': tf,
                    'direction': trend_direction,
                    'wh': wh,
                    'hc': hc,
                    'strength': signal_strength,
                    'is_extreme': is_extreme,
                    'analysis': trend_analysis
                })
        
        if not leading_signals:
            return None
        
        # 選擇最強的先行信號
        strongest_signal = max(leading_signals, key=lambda x: x['strength'])
        
        return {
            'type': 'leading',
            'direction': strongest_signal['direction'],
            'timeframe': strongest_signal['timeframe'],
            'wh': strongest_signal['wh'],
            'hc': strongest_signal['hc'],
            'strength': strongest_signal['strength'],
            'is_extreme': strongest_signal['is_extreme'],
            'trend_analysis': strongest_signal['analysis']
        }
    
    def get_long_term_signal(self, indicators: Dict[str, dict]) -> Optional[Dict]:
        """
        獲取長週期主要訊號
        基於 1h, 4h 和 1d 週期的完整趨勢分析
        """
        long_term_indicators = {
            tf: indicators[tf] 
            for tf in config.LONG_TERM_TIMEFRAMES 
            if tf in indicators
        }
        
        if not long_term_indicators:
            return None
        
        # 使用趨勢分析結果進行判斷
        trend_signals = []
        for tf, data in long_term_indicators.items():
            trend_direction = data.get('trend_direction', '')
            trend_description = data.get('trend_description', '')
            trend_analysis = data.get('trend_analysis', {})
            
            if trend_direction and trend_description:
                trend_signals.append({
                    'timeframe': tf,
                    'direction': trend_direction,
                    'description': trend_description,
                    'analysis': trend_analysis,
                    'wh': data['wh'],
                    'hc': data['hc']
                })
        
        if not trend_signals:
            return None
        
        # 找出最強的趨勢信號
        strongest_signal = max(trend_signals, 
                             key=lambda x: self._calculate_signal_strength(x['analysis']))
        
        # 計算加權平均作為參考
        weighted_wh, weighted_hc = self.calculate_weighted_signal(long_term_indicators)
        
        return {
            'type': 'main',
            'direction': strongest_signal['direction'],
            'description': strongest_signal['description'],
            'weighted_wh': weighted_wh,
            'weighted_hc': weighted_hc,
            'primary_timeframe': strongest_signal['timeframe'],
            'primary_wh': strongest_signal['wh'],
            'primary_hc': strongest_signal['hc'],
            'trend_analysis': strongest_signal['analysis'],
            'all_timeframes': long_term_indicators
        }
    
    def _calculate_signal_strength(self, trend_analysis: Dict) -> float:
        """計算信號強度"""
        if not trend_analysis:
            return 0.0
        
        strength = 0.0
        
        # 趨勢強度
        wh_trend = trend_analysis.get('wh_long_trend', '')
        hc_trend = trend_analysis.get('hc_long_trend', '')
        
        if '強力' in wh_trend:
            strength += 2.0
        elif '溫和' in wh_trend:
            strength += 1.5
        elif '微弱' in wh_trend:
            strength += 1.0
        
        if '強力' in hc_trend:
            strength += 2.0
        elif '溫和' in hc_trend:
            strength += 1.5
        elif '微弱' in hc_trend:
            strength += 1.0
        
        # 動能強度
        wh_momentum = trend_analysis.get('wh_momentum', '')
        hc_momentum = trend_analysis.get('hc_momentum', '')
        
        if '極強' in wh_momentum:
            strength += 1.5
        elif '強勁' in wh_momentum:
            strength += 1.2
        elif '中等' in wh_momentum:
            strength += 1.0
        
        if '極強' in hc_momentum:
            strength += 1.5
        elif '強勁' in hc_momentum:
            strength += 1.2
        elif '中等' in hc_momentum:
            strength += 1.0
        
        # 極端市場加強
        if trend_analysis.get('is_extreme_market', False):
            strength += 2.0
        
        # 趨勢強度值
        trend_strength_value = trend_analysis.get('trend_strength', 0.0)
        strength += trend_strength_value * 0.5
        
        return strength
    
    def get_short_term_signals(self, indicators: Dict[str, dict]) -> List[Dict]:
        """
        獲取短週期先行訊號
        基於 5m 和 15m 週期的趨勢分析
        """
        short_term_signals = []
        
        for tf in config.SHORT_TERM_TIMEFRAMES:
            if tf in indicators:
                data = indicators[tf]
                trend_direction = data.get('trend_direction', '')
                trend_description = data.get('trend_description', '')
                trend_analysis = data.get('trend_analysis', {})
                
                # 使用趨勢分析結果
                if trend_direction and trend_description:
                    direction = trend_direction
                    description = trend_description
                else:
                    # 回退到簡單判斷
                    direction, description = self.calculator.interpret_signal(data['wh'], data['hc'])
                
                short_term_signals.append({
                    'timeframe': tf,
                    'wh': data['wh'],
                    'hc': data['hc'],
                    'direction': direction,
                    'description': description,
                    'trend_analysis': trend_analysis,
                    'is_leading': self._is_leading_signal(data, trend_analysis)
                })
        
        return short_term_signals
    
    def _is_leading_signal(self, data: Dict, trend_analysis: Dict) -> bool:
        """判斷是否為先行信號"""
        # 小週期強烈信號
        strength = self._calculate_signal_strength(trend_analysis)
        if strength > 3.0:
            return True
        
        # 極端市場
        if trend_analysis.get('is_extreme_market', False):
            return True
        
        # 動能極強
        momentum = trend_analysis.get('wh_momentum', '')
        if momentum in ['極強', '強勁']:
            return True
        
        return False
    
    def check_resonance(self, indicators: Dict[str, dict]) -> Dict:
        """
        檢查多週期共振
        使用趨勢分析進行更精確的共振判斷
        """
        directions = {}
        trend_strengths = {}
        leading_signals = []
        
        for tf, data in indicators.items():
            trend_direction = data.get('trend_direction', '')
            trend_analysis = data.get('trend_analysis', {})
            
            if trend_direction:
                direction = trend_direction
                strength = self._calculate_signal_strength(trend_analysis)
                
                # 檢查是否為先行信號
                if tf in config.SHORT_TERM_TIMEFRAMES and self._is_leading_signal(data, trend_analysis):
                    leading_signals.append({
                        'timeframe': tf,
                        'direction': direction,
                        'strength': strength
                    })
            else:
                direction, _ = self.calculator.interpret_signal(data['wh'], data['hc'])
                strength = 1.0
            
            if direction not in directions:
                directions[direction] = []
                trend_strengths[direction] = 0.0
            
            directions[direction].append(tf)
            trend_strengths[direction] += strength
        
        # 找出最強共振的方向
        if directions:
            # 考慮趨勢強度的共振
            max_direction = max(trend_strengths.keys(), key=lambda x: trend_strengths[x])
            resonance_count = len(directions[max_direction])
            resonance_timeframes = directions[max_direction]
            total_strength = trend_strengths[max_direction]
            
            # 檢查是否有先行信號共振
            leading_resonance = any(
                signal['direction'] == max_direction 
                for signal in leading_signals
            )
            
            return {
                'has_resonance': resonance_count >= 2 and total_strength > 3.0,
                'resonance_direction': max_direction,
                'resonance_count': resonance_count,
                'resonance_strength': total_strength,
                'resonance_timeframes': resonance_timeframes,
                'has_leading_resonance': leading_resonance,
                'leading_signals': leading_signals,
                'all_directions': directions,
                'all_strengths': trend_strengths
            }
        
        return {
            'has_resonance': False,
            'resonance_direction': '中性',
            'resonance_count': 0,
            'resonance_strength': 0.0,
            'resonance_timeframes': [],
            'has_leading_resonance': False,
            'leading_signals': [],
            'all_directions': {},
            'all_strengths': {}
        }
    
    def analyze_symbol(self, symbol: str, all_indicators: Dict[str, dict]) -> Dict:
        """
        分析單個交易對的所有週期
        使用完整的趨勢分析結果，結合大小週期
        """
        if not all_indicators:
            logger.warning(f"No indicators for {symbol}")
            return None
        
        # 獲取小週期先行信號
        leading_signal = self.get_leading_signal_from_short_timeframes(all_indicators)
        
        # 獲取長週期主要訊號（現在包含1h周期）
        main_signal = self.get_long_term_signal(all_indicators)
        
        # 獲取短週期先行訊號
        short_signals = self.get_short_term_signals(all_indicators)
        
        # 檢查共振（基於趨勢分析）
        resonance = self.check_resonance(all_indicators)
        
        # 獲取最新時間戳
        timestamps = [data['timestamp'] for data in all_indicators.values() if 'timestamp' in data]
        latest_timestamp = max(timestamps) if timestamps else int(datetime.now().timestamp() * 1000)
        
        return {
            'symbol': symbol,
            'timestamp': latest_timestamp,
            'main_signal': main_signal,
            'leading_signal': leading_signal,
            'short_signals': short_signals,
            'resonance': resonance,
            'all_indicators': all_indicators,
            'has_extreme_market': any(
                data.get('trend_analysis', {}).get('is_extreme_market', False)
                for data in all_indicators.values()
            )
        }
    
    def should_send_alert(self, analysis: Dict, previous_analysis: Optional[Dict] = None) -> bool:
        """
        判斷是否應該發送警報
        使用趨勢分析進行更精確的判斷
        """
        if not analysis or not analysis.get('main_signal'):
            return False
        
        current_direction = analysis['main_signal']['direction']
        current_strength = analysis['main_signal'].get('trend_analysis', {})
        
        # 極端市場情況下總是發送警報
        if analysis.get('has_extreme_market', False):
            logger.info("Extreme market detected, sending alert")
            return True
        
        # 有先行信號共振時發送警報
        resonance = analysis.get('resonance', {})
        if resonance.get('has_leading_resonance'):
            return True
        
        # 中性訊號不發送，除非有強烈共振
        if current_direction == '中性' or current_direction == '市場整理':
            if resonance.get('has_resonance') and resonance.get('resonance_strength', 0) > 5.0:
                return True
            return False
        
        # 如果沒有歷史記錄，發送
        if not previous_analysis:
            return True
        
        # 如果方向改變，發送
        previous_direction = previous_analysis.get('main_signal', {}).get('direction')
        if current_direction != previous_direction:
            return True
        
        # 如果有強烈的短週期訊號或共振，也發送
        short_signals = analysis.get('short_signals', [])
        for signal in short_signals:
            if signal.get('is_leading'):
                return True
        
        if resonance.get('has_resonance') and resonance.get('resonance_strength', 0) > 4.0:
            return True
        
        return False
    
    def get_signal_strength(self, trend_analysis: Dict) -> str:
        """
        獲取訊號強度（基於趨勢分析）
        """
        if not trend_analysis:
            return "😐 未知"
        
        strength = self._calculate_signal_strength(trend_analysis)
        
        if strength > 6.0:
            return "🔥 極強"
        elif strength > 4.0:
            return "💪 強"
        elif strength > 2.0:
            return "👍 中等"
        elif strength > 1.0:
            return "👌 弱"
        else:
            return "😐 極弱"