# database.py
"""
資料庫管理模組 - 使用 SQLite 儲存歷史數據
"""

import sqlite3
import pandas as pd
from datetime import datetime
import json
from typing import Optional, List, Dict
import config

class DatabaseManager:
    def __init__(self, db_path: str = config.DATABASE_PATH):
        self.db_path = db_path
        self.init_database()
    
    def init_database(self):
        """初始化資料庫表"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # 創建未平倉量表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS open_interest (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                timeframe TEXT NOT NULL,
                timestamp INTEGER NOT NULL,
                open_interest REAL,
                volume REAL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(symbol, timeframe, timestamp)
            )
        ''')
        
        # 創建持倉比表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS position_ratio (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                timeframe TEXT NOT NULL,
                timestamp INTEGER NOT NULL,
                long_short_ratio REAL,
                long_account REAL,
                short_account REAL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(symbol, timeframe, timestamp)
            )
        ''')
        
        # 創建帳戶比表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS account_ratio (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                timeframe TEXT NOT NULL,
                timestamp INTEGER NOT NULL,
                long_short_ratio REAL,
                long_account REAL,
                short_account REAL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(symbol, timeframe, timestamp)
            )
        ''')
        
        # 創建指標表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS indicators (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                timeframe TEXT NOT NULL,
                timestamp INTEGER NOT NULL,
                wh REAL,
                hc REAL,
                delta_oi REAL,
                delta_vol REAL,
                delta_position_ratio REAL,
                delta_account_ratio REAL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(symbol, timeframe, timestamp)
            )
        ''')
        
        # 創建訊號表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS signals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                signal_type TEXT NOT NULL,
                direction TEXT NOT NULL,
                timeframe TEXT,
                wh REAL,
                hc REAL,
                details TEXT,
                timestamp INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        conn.commit()
        conn.close()
    
    def save_open_interest(self, symbol: str, timeframe: str, data: pd.DataFrame):
        """儲存未平倉量數據"""
        conn = sqlite3.connect(self.db_path)
        
        for _, row in data.iterrows():
            try:
                conn.execute('''
                    INSERT OR REPLACE INTO open_interest 
                    (symbol, timeframe, timestamp, open_interest, volume)
                    VALUES (?, ?, ?, ?, ?)
                ''', (symbol, timeframe, int(row['timestamp']), 
                      float(row['sumOpenInterest']), float(row['sumOpenInterestValue'])))
            except Exception as e:
                print(f"Error saving open interest: {e}")
        
        conn.commit()
        conn.close()
    
    def save_position_ratio(self, symbol: str, timeframe: str, data: pd.DataFrame):
        """儲存持倉比數據"""
        conn = sqlite3.connect(self.db_path)
        
        for _, row in data.iterrows():
            try:
                conn.execute('''
                    INSERT OR REPLACE INTO position_ratio 
                    (symbol, timeframe, timestamp, long_short_ratio, long_account, short_account)
                    VALUES (?, ?, ?, ?, ?, ?)
                ''', (symbol, timeframe, int(row['timestamp']), 
                      float(row['longShortRatio']), float(row['longAccount']), float(row['shortAccount'])))
            except Exception as e:
                print(f"Error saving position ratio: {e}")
        
        conn.commit()
        conn.close()
    
    def save_account_ratio(self, symbol: str, timeframe: str, data: pd.DataFrame):
        """儲存帳戶比數據"""
        conn = sqlite3.connect(self.db_path)
        
        for _, row in data.iterrows():
            try:
                conn.execute('''
                    INSERT OR REPLACE INTO account_ratio 
                    (symbol, timeframe, timestamp, long_short_ratio, long_account, short_account)
                    VALUES (?, ?, ?, ?, ?, ?)
                ''', (symbol, timeframe, int(row['timestamp']), 
                      float(row['longShortRatio']), float(row['longAccount']), float(row['shortAccount'])))
            except Exception as e:
                print(f"Error saving account ratio: {e}")
        
        conn.commit()
        conn.close()
    
    def save_indicators(self, symbol: str, timeframe: str, timestamp: int, 
                       wh: float, hc: float, delta_oi: float, delta_vol: float,
                       delta_position_ratio: float, delta_account_ratio: float):
        """儲存計算的指標"""
        conn = sqlite3.connect(self.db_path)
        
        try:
            conn.execute('''
                INSERT OR REPLACE INTO indicators 
                (symbol, timeframe, timestamp, wh, hc, delta_oi, delta_vol, 
                 delta_position_ratio, delta_account_ratio)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (symbol, timeframe, timestamp, wh, hc, delta_oi, delta_vol,
                  delta_position_ratio, delta_account_ratio))
            
            conn.commit()
        except Exception as e:
            print(f"Error saving indicators: {e}")
        finally:
            conn.close()
    
    def save_signal(self, symbol: str, signal_type: str, direction: str,
                   timeframe: Optional[str], wh: float, hc: float, 
                   details: Dict, timestamp: int):
        """儲存訊號"""
        conn = sqlite3.connect(self.db_path)
        
        try:
            conn.execute('''
                INSERT INTO signals 
                (symbol, signal_type, direction, timeframe, wh, hc, details, timestamp)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''', (symbol, signal_type, direction, timeframe, wh, hc, 
                  json.dumps(details), timestamp))
            
            conn.commit()
        except Exception as e:
            print(f"Error saving signal: {e}")
        finally:
            conn.close()
    
    def get_open_interest(self, symbol: str, timeframe: str, limit: int = 100) -> pd.DataFrame:
        """獲取未平倉量數據"""
        conn = sqlite3.connect(self.db_path)
        
        query = '''
            SELECT timestamp, open_interest, volume
            FROM open_interest
            WHERE symbol = ? AND timeframe = ?
            ORDER BY timestamp DESC
            LIMIT ?
        '''
        
        df = pd.read_sql_query(query, conn, params=(symbol, timeframe, limit))
        conn.close()
        
        return df.sort_values('timestamp').reset_index(drop=True)
    
    def get_position_ratio(self, symbol: str, timeframe: str, limit: int = 100) -> pd.DataFrame:
        """獲取持倉比數據"""
        conn = sqlite3.connect(self.db_path)
        
        query = '''
            SELECT timestamp, long_short_ratio, long_account, short_account
            FROM position_ratio
            WHERE symbol = ? AND timeframe = ?
            ORDER BY timestamp DESC
            LIMIT ?
        '''
        
        df = pd.read_sql_query(query, conn, params=(symbol, timeframe, limit))
        conn.close()
        
        return df.sort_values('timestamp').reset_index(drop=True)
    
    def get_account_ratio(self, symbol: str, timeframe: str, limit: int = 100) -> pd.DataFrame:
        """獲取帳戶比數據"""
        conn = sqlite3.connect(self.db_path)
        
        query = '''
            SELECT timestamp, long_short_ratio, long_account, short_account
            FROM account_ratio
            WHERE symbol = ? AND timeframe = ?
            ORDER BY timestamp DESC
            LIMIT ?
        '''
        
        df = pd.read_sql_query(query, conn, params=(symbol, timeframe, limit))
        conn.close()
        
        return df.sort_values('timestamp').reset_index(drop=True)
    
    def get_latest_indicators(self, symbol: str, timeframe: str) -> Optional[Dict]:
        """獲取最新指標"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT wh, hc, timestamp
            FROM indicators
            WHERE symbol = ? AND timeframe = ?
            ORDER BY timestamp DESC
            LIMIT 1
        ''', (symbol, timeframe))
        
        result = cursor.fetchone()
        conn.close()
        
        if result:
            return {
                'wh': result[0],
                'hc': result[1],
                'timestamp': result[2]
            }
        return None