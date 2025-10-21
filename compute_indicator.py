# compute_indicator.py
"""
指標計算模組 - 計算 WH (Whale Hunter) 和 HC (Holder Concentration) 指標
包含基於完整歷史數據的趨勢判斷和狀態管理
支援極端行情直接轉換和小週期先行信號
"""

import pandas as pd
import numpy as np
from typing import Tuple, Optional, Dict, List
import config
import logging
from datetime import datetime, timedelta

logging.basicConfig(level=config.LOG_LEVEL)
logger = logging.getLogger(__name__)

class SignalStateManager:
    """信號狀態管理器 - 支援極端行情直接轉換"""
    
    def __init__(self):
        self.symbol_states = {}  # 儲存各交易對的狀態
        self.state_history = {}  # 狀態歷史記錄
        self.extreme_threshold = 2.5  # 極端行情閾值
        self.direct_reversal_threshold = 3.0  # 直接反轉閾值
    
    def get_previous_state(self, symbol: str, timeframe: str) -> str:
        """獲取前一個狀態"""
        key = f"{symbol}_{timeframe}"
        return self.symbol_states.get(key, "中性")
    
    def update_state(self, symbol: str, timeframe: str, new_state: str, wh: float, hc: float, trend_analysis: Dict):
        """更新狀態，支援極端行情直接轉換"""
        key = f"{symbol}_{timeframe}"
        previous_state = self.symbol_states.get(key, "中性")
        
        # 記錄狀態歷史
        if key not in self.state_history:
            self.state_history[key] = []
        
        self.state_history[key].append({
            'timestamp': datetime.now(),
            'previous_state': previous_state,
            'new_state': new_state,
            'wh': wh,
            'hc': hc,
            'is_extreme': self._is_extreme_move(wh, hc, trend_analysis)
        })
        
        # 保持最近100條記錄
        if len(self.state_history[key]) > 100:
            self.state_history[key] = self.state_history[key][-100:]
        
        # 更新當前狀態
        self.symbol_states[key] = new_state
        return new_state
    
    def _is_extreme_move(self, wh: float, hc: float, trend_analysis: Dict) -> bool:
        """判斷是否為極端行情"""
        # 1. 指標值極端
        if abs(wh) > self.extreme_threshold or abs(hc) > self.extreme_threshold:
            return True
        
        # 2. 波動性極高
        volatility = trend_analysis.get('wh_volatility', '')
        if volatility in ['極高波動', '高波動']:
            return True
        
        # 3. 動能極強
        momentum = trend_analysis.get('wh_momentum', '')
        if momentum in ['極強', '強勁']:
            return True
        
        return False
    
    def validate_state_transition(self, previous_state: str, proposed_state: str, 
                                wh: float, hc: float, trend_analysis: Dict) -> str:
        """驗證狀態轉換是否合理，支援極端行情直接轉換"""
        
        # 檢查是否為極端行情
        is_extreme = self._is_extreme_move(wh, hc, trend_analysis)
        
        # 極端行情允許直接轉換
        if is_extreme:
            logger.info(f"Extreme move detected: WH={wh:.2f}, HC={hc:.2f}, allowing direct transition")
            return proposed_state
        
        # 正常行情的狀態轉換路徑
        valid_transitions = {
            "中性": ["多頭進場", "空頭進場", "中性", "多頭持倉", "空頭持倉"],
            "多頭進場": ["多頭持倉", "多頭平倉", "中性", "空頭平倉"],
            "多頭持倉": ["多頭平倉", "多頭持倉", "中性", "空頭平倉"],
            "多頭平倉": ["空頭進場", "中性", "多頭進場", "空頭持倉"],
            "空頭進場": ["空頭持倉", "空頭平倉", "中性", "多頭平倉"],
            "空頭持倉": ["空頭平倉", "空頭持倉", "中性", "多頭平倉"],
            "空頭平倉": ["多頭進場", "中性", "空頭進場", "多頭持倉"]
        }
        
        # 如果前一個狀態不存在，允許任何轉換
        if previous_state not in valid_transitions:
            return proposed_state
        
        # 檢查轉換是否有效
        if proposed_state in valid_transitions[previous_state]:
            return proposed_state
        else:
            # 無效轉換，返回中性狀態
            logger.warning(f"Invalid state transition: {previous_state} -> {proposed_state}")
            return "中性"

class IndicatorCalculator:
    def __init__(self, zscore_window: int = config.ZSCORE_WINDOW):
        self.zscore_window = zscore_window
        self.state_manager = SignalStateManager()
    
    def calculate_zscore(self, series: pd.Series, window: int = None) -> pd.Series:
        """計算 Z-score"""
        if window is None:
            window = self.zscore_window
        
        # 使用滾動窗口計算 Z-score
        rolling_mean = series.rolling(window=window, min_periods=1).mean()
        rolling_std = series.rolling(window=window, min_periods=1).std()
        
        # 避免除以零
        rolling_std = rolling_std.replace(0, np.nan)
        
        zscore = (series - rolling_mean) / rolling_std
        zscore = zscore.fillna(0)
        
        return zscore
    
    def calculate_delta(self, series: pd.Series) -> pd.Series:
        """計算變化率 (當前值 - 前一個值) / 前一個值"""
        # 避免除以零
        prev_series = series.shift(1)
        prev_series = prev_series.replace(0, np.nan)
        
        delta = (series - prev_series) / prev_series
        delta = delta.fillna(0)
        
        return delta
    
    def calculate_wh(self, oi_data: pd.DataFrame) -> Tuple[pd.Series, pd.Series, pd.Series]:
        """
        計算 WH (Whale Hunter) 指標
        WH = Zscore(ΔOI + ΔVol)
        
        Returns:
            wh: WH 指標值
            delta_oi: 未平倉量變化率
            delta_vol: 成交量變化率
        """
        if oi_data is None or len(oi_data) < 2:
            logger.warning("Insufficient data for WH calculation")
            return pd.Series([0]), pd.Series([0]), pd.Series([0])
        
        # 確保數據按時間排序
        oi_data = oi_data.sort_values('timestamp').reset_index(drop=True)
        
        try:
            # 從資料庫讀取的列名是 'open_interest' 和 'volume'
            # 而不是原始API的 'sumOpenInterest' 和 'sumOpenInterestValue'
            oi_column = 'open_interest' if 'open_interest' in oi_data.columns else 'sumOpenInterest'
            vol_column = 'volume' if 'volume' in oi_data.columns else 'sumOpenInterestValue'
            
            # 計算未平倉量變化率
            delta_oi = self.calculate_delta(oi_data[oi_column])
            
            # 計算成交量變化率
            delta_vol = self.calculate_delta(oi_data[vol_column])
            
            # WH = Zscore(ΔOI + ΔVol)
            combined = delta_oi + delta_vol
            wh = self.calculate_zscore(combined)
            
            return wh, delta_oi, delta_vol
            
        except KeyError as e:
            logger.error(f"Column not found in OI data: {e}")
            logger.error(f"Available columns: {oi_data.columns.tolist()}")
            return pd.Series([0]), pd.Series([0]), pd.Series([0])
    
    def calculate_hc(self, position_data: pd.DataFrame, account_data: pd.DataFrame) -> Tuple[pd.Series, pd.Series, pd.Series]:
        """
        計算 HC (Holder Concentration) 指標
        HC = Zscore((ΔPositionRatio + ΔAccountRatio) / 2)
        
        Returns:
            hc: HC 指標值
            delta_position_ratio: 持倉比變化
            delta_account_ratio: 帳戶比變化
        """
        if position_data is None or len(position_data) < 2:
            logger.warning("Insufficient position data for HC calculation")
            return pd.Series([0]), pd.Series([0]), pd.Series([0])
        
        if account_data is None or len(account_data) < 2:
            logger.warning("Insufficient account data for HC calculation")
            return pd.Series([0]), pd.Series([0]), pd.Series([0])
        
        # 確保數據按時間排序
        position_data = position_data.sort_values('timestamp').reset_index(drop=True)
        account_data = account_data.sort_values('timestamp').reset_index(drop=True)
        
        try:
            # 從資料庫讀取的列名是 'long_short_ratio'
            # 而不是原始API的 'longShortRatio'
            position_ratio_column = 'long_short_ratio' if 'long_short_ratio' in position_data.columns else 'longShortRatio'
            account_ratio_column = 'long_short_ratio' if 'long_short_ratio' in account_data.columns else 'longShortRatio'
            
            # 計算持倉比變化
            delta_position_ratio = position_data[position_ratio_column].diff()
            delta_position_ratio = delta_position_ratio.fillna(0)
            
            # 計算帳戶比變化
            delta_account_ratio = account_data[account_ratio_column].diff()
            delta_account_ratio = delta_account_ratio.fillna(0)
            
            # 對齊兩個 Series（以較短的為準）
            min_len = min(len(delta_position_ratio), len(delta_account_ratio))
            delta_position_ratio = delta_position_ratio.iloc[:min_len]
            delta_account_ratio = delta_account_ratio.iloc[:min_len]
            
            # HC = Zscore((ΔPositionRatio + ΔAccountRatio) / 2)
            combined = (delta_position_ratio + delta_account_ratio) / 2
            hc = self.calculate_zscore(combined)
            
            return hc, delta_position_ratio, delta_account_ratio
            
        except KeyError as e:
            logger.error(f"Column not found in ratio data: {e}")
            if position_data is not None:
                logger.error(f"Position data columns: {position_data.columns.tolist()}")
            if account_data is not None:
                logger.error(f"Account data columns: {account_data.columns.tolist()}")
            return pd.Series([0]), pd.Series([0]), pd.Series([0])
    
    def analyze_trend_from_full_history(self, wh_series: pd.Series, hc_series: pd.Series) -> Dict:
        """
        基於完整的歷史數據分析趨勢
        使用288個數據點進行全面趨勢分析
        """
        result = {
            'wh_long_trend': '數據不足',
            'hc_long_trend': '數據不足',
            'wh_short_trend': '數據不足',
            'hc_short_trend': '數據不足',
            'wh_momentum': '數據不足',
            'hc_momentum': '數據不足',
            'wh_volatility': '數據不足',
            'hc_volatility': '數據不足',
            'correlation': '數據不足',
            'wh_support_resistance': {"support": "數據不足", "resistance": "數據不足", "current_position": "數據不足"},
            'hc_support_resistance': {"support": "數據不足", "resistance": "數據不足", "current_position": "數據不足"},
            'data_points': 0,
            'trend_strength': 0.0,
            'is_extreme_market': False
        }
        
        if len(wh_series) < 10 or len(hc_series) < 10:
            result['data_points'] = min(len(wh_series), len(hc_series))
            return result
        
        # 確保數據長度一致
        min_len = min(len(wh_series), len(hc_series))
        wh_series = wh_series.iloc[-min_len:]
        hc_series = hc_series.iloc[-min_len:]
        
        try:
            # 1. 長期趨勢分析 (使用全部數據)
            wh_long_trend = self._calculate_linear_trend(wh_series)
            hc_long_trend = self._calculate_linear_trend(hc_series)
            
            # 2. 短期趨勢分析 (最近50個點)
            wh_short_trend = self._calculate_linear_trend(wh_series.tail(50)) if len(wh_series) >= 50 else wh_long_trend
            hc_short_trend = self._calculate_linear_trend(hc_series.tail(50)) if len(hc_series) >= 50 else hc_long_trend
            
            # 3. 動能分析
            wh_momentum = self._calculate_momentum(wh_series)
            hc_momentum = self._calculate_momentum(hc_series)
            
            # 4. 波動性分析
            wh_volatility = self._calculate_volatility(wh_series)
            hc_volatility = self._calculate_volatility(hc_series)
            
            # 5. 相關性分析
            correlation = self._calculate_correlation(wh_series, hc_series)
            
            # 6. 支撐阻力分析
            wh_support_resistance = self._analyze_support_resistance(wh_series)
            hc_support_resistance = self._analyze_support_resistance(hc_series)
            
            # 7. 趨勢強度
            trend_strength = self._calculate_trend_strength(wh_series, hc_series)
            
            # 8. 極端市場判斷
            is_extreme_market = self._is_extreme_market(wh_series, hc_series, wh_volatility)
            
            result.update({
                'wh_long_trend': wh_long_trend,
                'hc_long_trend': hc_long_trend,
                'wh_short_trend': wh_short_trend,
                'hc_short_trend': hc_short_trend,
                'wh_momentum': wh_momentum,
                'hc_momentum': hc_momentum,
                'wh_volatility': wh_volatility,
                'hc_volatility': hc_volatility,
                'correlation': correlation,
                'wh_support_resistance': wh_support_resistance,
                'hc_support_resistance': hc_support_resistance,
                'data_points': min_len,
                'trend_strength': trend_strength,
                'is_extreme_market': is_extreme_market
            })
            
        except Exception as e:
            logger.error(f"Error in trend analysis: {e}")
        
        return result
    
    def _calculate_trend_strength(self, wh_series: pd.Series, hc_series: pd.Series) -> float:
        """計算趨勢強度"""
        if len(wh_series) < 20 or len(hc_series) < 20:
            return 0.0
        
        try:
            # 計算最近20個點的趨勢斜率
            wh_recent = wh_series.tail(20)
            hc_recent = hc_series.tail(20)
            
            x = np.arange(len(wh_recent))
            wh_slope = np.polyfit(x, wh_recent.values, 1)[0]
            hc_slope = np.polyfit(x, hc_recent.values, 1)[0]
            
            # 綜合趨勢強度
            trend_strength = (abs(wh_slope) + abs(hc_slope)) * 10
            
            return min(trend_strength, 10.0)  # 限制在0-10之間
        except:
            return 0.0
    
    def _is_extreme_market(self, wh_series: pd.Series, hc_series: pd.Series, volatility: str) -> bool:
        """判斷是否為極端市場"""
        if len(wh_series) < 10:
            return False
        
        # 1. 當前指標值極端
        current_wh = wh_series.iloc[-1] if len(wh_series) > 0 else 0
        current_hc = hc_series.iloc[-1] if len(hc_series) > 0 else 0
        
        if abs(current_wh) > 2.5 or abs(current_hc) > 2.5:
            return True
        
        # 2. 波動性極高
        if volatility in ['極高波動', '高波動']:
            return True
        
        # 3. 近期劇烈變動
        if len(wh_series) >= 5:
            wh_change = abs(wh_series.iloc[-1] - wh_series.iloc[-5])
            if wh_change > 2.0:
                return True
        
        return False
    
    def _calculate_linear_trend(self, series: pd.Series) -> str:
        """計算線性趨勢"""
        if len(series) < 2:
            return "數據不足"
        
        try:
            x = np.arange(len(series))
            y = series.values
            
            # 線性回歸
            slope, intercept = np.polyfit(x, y, 1)
            
            # 計算趨勢強度
            trend_strength = abs(slope) * len(series)
            
            if slope > 0.001:
                if trend_strength > 1.0:
                    return "強力上升"
                elif trend_strength > 0.5:
                    return "溫和上升"
                else:
                    return "微弱上升"
            elif slope < -0.001:
                if trend_strength > 1.0:
                    return "強力下降"
                elif trend_strength > 0.5:
                    return "溫和下降"
                else:
                    return "微弱下降"
            else:
                return "橫向整理"
        except:
            return "計算錯誤"
    
    def _calculate_momentum(self, series: pd.Series) -> str:
        """計算動能"""
        if len(series) < 5:
            return "數據不足"
        
        try:
            # 計算多個時間段的動能
            momentum_1 = series.iloc[-1] - series.iloc[-2] if len(series) >= 2 else 0
            momentum_5 = series.iloc[-1] - series.iloc[-5] if len(series) >= 5 else 0
            momentum_10 = series.iloc[-1] - series.iloc[-10] if len(series) >= 10 else 0
            
            avg_momentum = (momentum_1 + momentum_5 + momentum_10) / 3
            
            if abs(avg_momentum) > 2.0:
                return "極強"
            elif abs(avg_momentum) > 1.0:
                return "強勁"
            elif abs(avg_momentum) > 0.5:
                return "中等"
            elif abs(avg_momentum) > 0.1:
                return "微弱"
            else:
                return "停滯"
        except:
            return "計算錯誤"
    
    def _calculate_volatility(self, series: pd.Series) -> str:
        """計算波動性"""
        if len(series) < 10:
            return "數據不足"
        
        try:
            volatility = series.std()
            
            if volatility > 2.0:
                return "極高波動"
            elif volatility > 1.0:
                return "高波動"
            elif volatility > 0.5:
                return "中等波動"
            elif volatility > 0.2:
                return "低波動"
            else:
                return "極低波動"
        except:
            return "計算錯誤"
    
    def _calculate_correlation(self, wh_series: pd.Series, hc_series: pd.Series) -> str:
        """計算 WH 和 HC 的相關性"""
        if len(wh_series) < 10 or len(hc_series) < 10:
            return "數據不足"
        
        try:
            correlation = wh_series.corr(hc_series)
            
            if pd.isna(correlation):
                return "無相關性"
            
            if correlation > 0.7:
                return "高度正相關"
            elif correlation > 0.3:
                return "中度正相關"
            elif correlation > -0.3:
                return "無相關性"
            elif correlation > -0.7:
                return "中度負相關"
            else:
                return "高度負相關"
        except:
            return "計算錯誤"
    
    def _analyze_support_resistance(self, series: pd.Series) -> Dict:
        """分析支撐阻力位"""
        if len(series) < 20:
            return {"support": "數據不足", "resistance": "數據不足", "current_position": "數據不足"}
        
        try:
            current_value = series.iloc[-1]
            recent_high = series.tail(20).max()
            recent_low = series.tail(20).min()
            mean_value = series.tail(20).mean()
            
            # 判斷當前位置
            if current_value > recent_high * 0.9:
                position = "接近阻力區"
            elif current_value < recent_low * 1.1:
                position = "接近支撐區"
            elif abs(current_value - mean_value) / mean_value < 0.1:
                position = "在中性區域"
            else:
                position = "在趨勢中"
            
            return {
                "support": f"{recent_low:.2f}",
                "resistance": f"{recent_high:.2f}",
                "current_position": position
            }
        except:
            return {"support": "計算錯誤", "resistance": "計算錯誤", "current_position": "計算錯誤"}
    
    def interpret_signal_with_comprehensive_trend(self, symbol: str, timeframe: str, 
                                                wh_series: pd.Series, hc_series: pd.Series,
                                                current_wh: float, current_hc: float) -> Tuple[str, str, Dict]:
        """
        基於完整歷史數據的綜合趨勢判斷訊號
        支援極端行情直接轉換和小週期先行信號
        """
        # 分析完整趨勢
        trend_analysis = self.analyze_trend_from_full_history(wh_series, hc_series)
        
        # 獲取前一個狀態
        previous_state = self.state_manager.get_previous_state(symbol, timeframe)
        
        # 根據指標值提出初始信號
        if current_wh > config.WH_THRESHOLD and current_hc > config.HC_THRESHOLD:
            # WH 上升 HC 上升 -> 多頭相關信號
            proposed_state = self._get_bullish_signal_state(trend_analysis, previous_state, current_wh, current_hc)
            
        elif current_wh > config.WH_THRESHOLD and current_hc < -config.HC_THRESHOLD:
            # WH 上升 HC 下降 -> 空頭相關信號
            proposed_state = self._get_bearish_signal_state(trend_analysis, previous_state, current_wh, current_hc)
            
        elif current_wh < -config.WH_THRESHOLD and current_hc > config.HC_THRESHOLD:
            # WH 下降 HC 上升 -> 空頭平倉相關
            proposed_state = self._get_short_covering_state(trend_analysis, previous_state, current_wh, current_hc)
            
        elif current_wh < -config.WH_THRESHOLD and current_hc < -config.HC_THRESHOLD:
            # WH 下降 HC 下降 -> 多頭平倉相關
            proposed_state = self._get_long_liquidation_state(trend_analysis, previous_state, current_wh, current_hc)
            
        else:
            # 中性情況
            proposed_state = self._get_neutral_state(trend_analysis, previous_state, current_wh, current_hc)
        
        # 驗證並更新狀態（支援極端行情直接轉換）
        final_state = self.state_manager.validate_state_transition(
            previous_state, proposed_state, current_wh, current_hc, trend_analysis
        )
        final_state = self.state_manager.update_state(symbol, timeframe, final_state, current_wh, current_hc, trend_analysis)
        
        # 根據最終狀態生成描述
        description = self._get_signal_description(final_state, trend_analysis, previous_state)
        
        return final_state, description, trend_analysis
    
    def _get_bullish_signal_state(self, trend_analysis: Dict, previous_state: str, current_wh: float, current_hc: float) -> str:
        """處理多頭相關信號，支援極端行情直接轉換"""
        # 檢查是否為極端行情
        is_extreme = trend_analysis.get('is_extreme_market', False)
        trend_strength = trend_analysis.get('trend_strength', 0.0)
        
        # 極端行情允許直接轉換
        if is_extreme and trend_strength > 5.0:
            if previous_state in ["空頭進場", "空頭持倉"]:
                logger.info("Extreme market: Direct reversal from bearish to bullish")
                return "多頭進場"
        
        wh_trend = trend_analysis.get('wh_long_trend', '')
        hc_trend = trend_analysis.get('hc_long_trend', '')
        
        # 檢查是否為強力多頭趨勢
        if '強力' in wh_trend and '強力' in hc_trend:
            return "多頭進場"
        
        # 如果前一個狀態已經是持倉或進場，則維持持倉
        if previous_state in ["多頭進場", "多頭持倉"]:
            return "多頭持倉"
        
        # 從平倉或中性狀態轉為進場
        if previous_state in ["多頭平倉", "空頭平倉", "中性"]:
            return "多頭進場"
        
        # 從空頭狀態轉換需要經過平倉
        if previous_state in ["空頭進場", "空頭持倉"]:
            return "空頭平倉"  # 先平空頭，再進多頭
        
        return "多頭進場"
    
    def _get_bearish_signal_state(self, trend_analysis: Dict, previous_state: str, current_wh: float, current_hc: float) -> str:
        """處理空頭相關信號，支援極端行情直接轉換"""
        # 檢查是否為極端行情
        is_extreme = trend_analysis.get('is_extreme_market', False)
        trend_strength = trend_analysis.get('trend_strength', 0.0)
        
        # 極端行情允許直接轉換
        if is_extreme and trend_strength > 5.0:
            if previous_state in ["多頭進場", "多頭持倉"]:
                logger.info("Extreme market: Direct reversal from bullish to bearish")
                return "空頭進場"
        
        wh_trend = trend_analysis.get('wh_long_trend', '')
        hc_trend = trend_analysis.get('hc_long_trend', '')
        
        # 檢查是否為強力空頭趨勢
        if '強力' in wh_trend and '強力下降' in hc_trend:
            return "空頭進場"
        
        # 如果前一個狀態已經是持倉或進場，則維持持倉
        if previous_state in ["空頭進場", "空頭持倉"]:
            return "空頭持倉"
        
        # 從平倉或中性狀態轉為進場
        if previous_state in ["空頭平倉", "多頭平倉", "中性"]:
            return "空頭進場"
        
        # 從多頭狀態轉換需要經過平倉
        if previous_state in ["多頭進場", "多頭持倉"]:
            return "多頭平倉"  # 先平多頭，再進空頭
        
        return "空頭進場"
    
    def _get_short_covering_state(self, trend_analysis: Dict, previous_state: str, current_wh: float, current_hc: float) -> str:
        """處理空頭平倉相關信號"""
        # 如果前一個狀態是空頭，則平倉
        if previous_state in ["空頭進場", "空頭持倉"]:
            return "空頭平倉"
        
        # 如果前一個狀態已經是平倉，檢查是否應該轉為中性或多頭
        if previous_state == "空頭平倉":
            wh_trend = trend_analysis.get('wh_long_trend', '')
            if '上升' in wh_trend:
                return "多頭進場"
            else:
                return "中性"
        
        # 其他情況轉為中性
        return "中性"
    
    def _get_long_liquidation_state(self, trend_analysis: Dict, previous_state: str, current_wh: float, current_hc: float) -> str:
        """處理多頭平倉相關信號"""
        # 如果前一個狀態是多頭，則平倉
        if previous_state in ["多頭進場", "多頭持倉"]:
            return "多頭平倉"
        
        # 如果前一個狀態已經是平倉，檢查是否應該轉為中性或空頭
        if previous_state == "多頭平倉":
            hc_trend = trend_analysis.get('hc_long_trend', '')
            if '下降' in hc_trend:
                return "空頭進場"
            else:
                return "中性"
        
        # 其他情況轉為中性
        return "中性"
    
    def _get_neutral_state(self, trend_analysis: Dict, previous_state: str, current_wh: float, current_hc: float) -> str:
        """處理中性信號"""
        # 檢查是否有輕微趨勢
        wh_trend = trend_analysis.get('wh_short_trend', '')
        hc_trend = trend_analysis.get('hc_short_trend', '')
        
        # 如果有輕微多頭跡象且前一個狀態是多頭
        if ('上升' in wh_trend or '上升' in hc_trend) and previous_state in ["多頭進場", "多頭持倉"]:
            return "多頭持倉"
        
        # 如果有輕微空頭跡象且前一個狀態是空頭
        if ('下降' in wh_trend or '下降' in hc_trend) and previous_state in ["空頭進場", "空頭持倉"]:
            return "空頭持倉"
        
        # 否則轉為中性
        return "中性"
    
    def _get_signal_description(self, signal_state: str, trend_analysis: Dict, previous_state: str) -> str:
        """根據信號狀態生成描述"""
        is_extreme = trend_analysis.get('is_extreme_market', False)
        trend_strength = trend_analysis.get('trend_strength', 0.0)
        
        descriptions = {
            "多頭進場": "巨鯨集中開多，趨勢開始向上，建議進場做多",
            "多頭持倉": "巨鯨維持多頭持倉，趨勢持續向上，建議持有多單",
            "多頭平倉": "巨鯨開始減碼多單，趨勢可能反轉，建議平倉多單",
            "空頭進場": "巨鯨集中開空，趨勢開始向下，建議進場做空",
            "空頭持倉": "巨鯨維持空頭持倉，趨勢持續向下，建議持有空單",
            "空頭平倉": "散戶空單平倉或巨鯨回補，趨勢可能反轉，建議平倉空單",
            "中性": "市場方向不明，WH與HC指標不一致，建議觀望"
        }
        
        base_description = descriptions.get(signal_state, "市場狀態不明")
        
        # 添加極端市場警告
        if is_extreme:
            base_description += " ⚠️極端行情"
        
        # 添加趨勢強度信息
        if trend_strength > 7.0:
            strength_text = "🔥信號強度極強"
        elif trend_strength > 4.0:
            strength_text = "💪信號強度強"
        elif trend_strength > 2.0:
            strength_text = "👍信號強度中等"
        else:
            strength_text = "👌信號強度弱"
        
        # 添加狀態轉換信息
        if signal_state != previous_state:
            transition_text = f" (從{previous_state}轉換)"
        else:
            transition_text = " (狀態持續)"
        
        return f"{base_description} | {strength_text}{transition_text}"

    def interpret_signal(self, wh: float, hc: float) -> Tuple[str, str]:
        """
        保持向後兼容的簡單判斷（僅供舊代碼使用）
        使用修正後的判斷邏輯矩陣
        """
        if wh > config.WH_THRESHOLD and hc > config.HC_THRESHOLD:
            return "多頭進場", "巨鯨集中開多，順勢做多"
        elif wh > config.WH_THRESHOLD and hc < -config.HC_THRESHOLD:
            return "空頭進場", "巨鯨集中開空或散戶追多，順勢做空"
        elif wh < -config.WH_THRESHOLD and hc > config.HC_THRESHOLD:
            return "空頭平倉", "散戶空單平倉或巨鯨回補，空單止盈或反轉"
        elif wh < -config.WH_THRESHOLD and hc < -config.HC_THRESHOLD:
            return "多頭平倉", "巨鯨減多或散戶接盤，多單止盈或反轉"
        else:
            return "中性", "WH 與 HC 不明顯或方向不一致，暫不建議操作"
    
    def calculate_indicators_for_data(self, data: dict) -> Optional[dict]:
        """計算單個週期的指標"""
        if not data or 'open_interest' not in data:
            logger.warning("No open interest data available for indicator calculation")
            return None
        
        try:
            # 計算 WH
            wh, delta_oi, delta_vol = self.calculate_wh(data.get('open_interest'))
            
            # 計算 HC
            hc, delta_position_ratio, delta_account_ratio = self.calculate_hc(
                data.get('position_ratio'),
                data.get('account_ratio')
            )
            
            # 獲取最新值
            result = {
                'wh': float(wh.iloc[-1]) if len(wh) > 0 else 0.0,
                'hc': float(hc.iloc[-1]) if len(hc) > 0 else 0.0,
                'delta_oi': float(delta_oi.iloc[-1]) if len(delta_oi) > 0 else 0.0,
                'delta_vol': float(delta_vol.iloc[-1]) if len(delta_vol) > 0 else 0.0,
                'delta_position_ratio': float(delta_position_ratio.iloc[-1]) if len(delta_position_ratio) > 0 else 0.0,
                'delta_account_ratio': float(delta_account_ratio.iloc[-1]) if len(delta_account_ratio) > 0 else 0.0,
                'timestamp': int(data['open_interest']['timestamp'].iloc[-1]) if len(data['open_interest']) > 0 else int(pd.Timestamp.now().timestamp() * 1000)
            }
            
            return result
            
        except Exception as e:
            logger.error(f"Error calculating indicators: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return None
    
    def get_direction_arrow(self, value: float) -> str:
        """根據數值返回方向箭頭"""
        if value > 0:
            return "↑"
        elif value < 0:
            return "↓"
        else:
            return "→"