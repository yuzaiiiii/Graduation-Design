"""
配置管理模块
统一管理所有敏感信息和配置项
"""
import os
from dotenv import load_dotenv
from typing import Optional

load_dotenv()


class Config:
    """配置类，集中管理所有配置项"""
    
    _instance = None
    _initialized = False
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        self._load_config()
    
    def _load_config(self):
        """加载所有配置项"""
        self.FLASK_SECRET_KEY = self._get_env('FLASK_SECRET_KEY', 'default_dev_key_please_change_in_production')
        
        self.DB_HOST = self._get_env('DB_HOST', 'localhost')
        self.DB_USER = self._get_env('DB_USER', 'root')
        self.DB_PASSWORD = self._get_env('DB_PASSWORD', '')
        self.DB_NAME = self._get_env('DB_NAME', 'movie_crawler_db')
        
        self.BAIDU_API_KEY = self._get_env('BAIDU_API_KEY', '')
        self.BAIDU_SECRET_KEY = self._get_env('BAIDU_SECRET_KEY', '')
        
        self.MAX_PAGES = self._get_int_env('MAX_PAGES', 50)
        self.MIN_DELAY = self._get_int_env('MIN_DELAY', 2)
        self.MAX_DELAY = self._get_int_env('MAX_DELAY', 5)
        self.RETRY_TIMES = self._get_int_env('RETRY_TIMES', 3)
        
        self.DB_POOL_SIZE = self._get_int_env('DB_POOL_SIZE', 5)
        self.DB_POOL_NAME = self._get_env('DB_POOL_NAME', 'movie_pool')
        
        self.USER_AGENTS = [
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Safari/605.1.15',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36 Edg/119.0.0.0'
        ]
    
    def _get_env(self, key: str, default: str = '') -> str:
        """获取环境变量"""
        return os.getenv(key, default)
    
    def _get_int_env(self, key: str, default: int = 0) -> int:
        """获取整数类型的环境变量"""
        value = os.getenv(key)
        if value is None:
            return default
        try:
            return int(value)
        except ValueError:
            return default
    
    def get_db_config(self) -> dict:
        """获取数据库连接配置字典"""
        return {
            'host': self.DB_HOST,
            'user': self.DB_USER,
            'password': self.DB_PASSWORD,
            'database': self.DB_NAME
        }
    
    def get_baidu_token_url(self) -> Optional[str]:
        """获取百度API Token URL"""
        if not self.BAIDU_API_KEY or not self.BAIDU_SECRET_KEY:
            return None
        return (
            f"https://aip.baidubce.com/oauth/2.0/token?"
            f"grant_type=client_credentials&client_id={self.BAIDU_API_KEY}"
            f"&client_secret={self.BAIDU_SECRET_KEY}"
        )
    
    def validate_production(self) -> list:
        """验证生产环境配置，返回警告列表"""
        warnings = []
        
        if self.FLASK_SECRET_KEY == 'default_dev_key_please_change_in_production':
            warnings.append('FLASK_SECRET_KEY 使用了默认值，生产环境必须修改')
        
        if not self.DB_PASSWORD:
            warnings.append('数据库密码为空，生产环境必须设置')
        
        return warnings


config = Config()
