import mysql.connector
from mysql.connector import Error
from config import DB_CONFIG, DOUBAN_DB_CONFIG
from utils import logger


class DatabaseConnection:
    """数据库连接单例类"""
    _instances = {}
    _lock = False

    def __new__(cls, db_type='default'):
        """创建或获取单例实例"""
        if db_type not in cls._instances:
            if not cls._lock:
                cls._lock = True
                cls._instances[db_type] = super(DatabaseConnection, cls).__new__(cls)
                cls._lock = False
            else:
                # 等待锁释放
                while cls._lock:
                    pass
                return cls.__new__(cls, db_type)
        return cls._instances[db_type]

    def __init__(self, db_type='default'):
        """初始化数据库连接"""
        if not hasattr(self, '_initialized'):
            self.db_type = db_type
            self.connection = None
            self._initialized = True

    def get_connection(self):
        """获取数据库连接"""
        if self.connection is None or not self.connection.is_connected():
            try:
                config = DB_CONFIG if self.db_type == 'default' else DOUBAN_DB_CONFIG
                self.connection = mysql.connector.connect(**config)
                logger.info(f"成功连接到数据库: {config.get('database')}")
            except Error as e:
                logger.error(f"数据库连接错误: {e}")
                self.connection = None
        return self.connection

    def close_connection(self):
        """关闭数据库连接"""
        if self.connection and self.connection.is_connected():
            try:
                self.connection.close()
                logger.info("数据库连接已关闭")
            except Error as e:
                logger.error(f"关闭数据库连接错误: {e}")
            finally:
                self.connection = None


# 创建默认数据库连接实例
db_connection = DatabaseConnection()

# 创建豆瓣评论数据库连接实例
douban_db_connection = DatabaseConnection(db_type='douban')
