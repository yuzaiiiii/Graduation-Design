"""
数据库连接单例模式模块
"""
import mysql.connector
from mysql.connector import Error
from config.settings import Config
from logger.app_logger import logger


class DatabaseConnection:
    """
    数据库连接单例类
    """
    _instance = None
    _connection = None

    def __new__(cls, config=None):
        """
        实现单例模式
        """
        if cls._instance is None:
            cls._instance = super(DatabaseConnection, cls).__new__(cls)
            cls._instance._config = config or Config.DB_CONFIG
        return cls._instance

    def get_connection(self):
        """
        获取数据库连接
        """
        if self._connection is None or not self._connection.is_connected():
            try:
                self._connection = mysql.connector.connect(**self._config)
                logger.info("数据库连接成功")
            except Error as e:
                logger.error(f"数据库连接错误: {e}")
                self._connection = None
        return self._connection

    def close_connection(self):
        """
        关闭数据库连接
        """
        if self._connection is not None and self._connection.is_connected():
            self._connection.close()
            self._connection = None
            logger.info("数据库连接已关闭")


def get_db_connection(config=None):
    """
    获取数据库连接的便捷函数
    """
    db_instance = DatabaseConnection(config)
    return db_instance.get_connection()
