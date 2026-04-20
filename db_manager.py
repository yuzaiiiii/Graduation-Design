"""
数据库连接池管理模块
提供统一的数据库连接管理，使用连接池提高性能
"""
import logging
from typing import Optional, List, Dict, Any
from contextlib import contextmanager
import mysql.connector
from mysql.connector import Error
from mysql.connector.pooling import MySQLConnectionPool
from config import config

logger = logging.getLogger(__name__)


class DatabaseManager:
    """数据库管理器类，管理数据库连接池和操作"""
    
    _instance = None
    _pool = None
    _initialized = False
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        self._init_pool()
    
    def _init_pool(self):
        """初始化连接池"""
        try:
            db_config = config.get_db_config()
            
            pool_config = {
                'pool_name': config.DB_POOL_NAME,
                'pool_size': config.DB_POOL_SIZE,
                'host': db_config['host'],
                'user': db_config['user'],
                'password': db_config['password'],
                'database': db_config['database'],
                'autocommit': True,
                'pool_reset_session': True
            }
            
            self._pool = MySQLConnectionPool(**pool_config)
            logger.info(f"数据库连接池初始化成功，池大小: {config.DB_POOL_SIZE}")
            
        except Error as e:
            logger.error(f"数据库连接池初始化失败: {e}")
            self._pool = None
    
    def get_connection(self):
        """从连接池获取连接"""
        if self._pool is None:
            logger.error("连接池未初始化，尝试创建新连接")
            try:
                db_config = config.get_db_config()
                return mysql.connector.connect(**db_config)
            except Error as e:
                    logger.error(f"获取数据库连接失败: {e}")
                    return None
        
        try:
            return self._pool.get_connection()
        except Error as e:
            logger.error(f"从连接池获取连接失败: {e}")
            return None
    
    @contextmanager
    def get_cursor(self, dictionary: bool = False):
        """
        上下文管理器，自动管理连接和游标
        使用方式:
            with db_manager.get_cursor() as cursor:
                cursor.execute(query)
        """
        connection = self.get_connection()
        if connection is None:
            yield None
            return
        
        try:
            cursor = connection.cursor(dictionary=dictionary)
            try:
                yield cursor
                connection.commit()
            except Exception as e:
                connection.rollback()
                raise e
            finally:
                cursor.close()
        finally:
            connection.close()
    
    def execute_query(self, query: str, params: tuple = None, dictionary: bool = False) -> Optional[List[Dict[str, Any]]]:
        """
        执行查询语句并返回结果
        
        Args:
            query: SQL查询语句
            params: 查询参数
            dictionary: 是否返回字典格式
        
        Returns:
            查询结果列表，失败返回None
        """
        with self.get_cursor(dictionary=dictionary) as cursor:
            if cursor is None:
                return None
            
            try:
                if params:
                    cursor.execute(query, params)
                else:
                    cursor.execute(query)
                
                result = cursor.fetchall()
                return result
            except Error as e:
                logger.error(f"执行查询失败: {e}, 查询: {query}")
                return None
    
    def execute_update(self, query: str, params: tuple = None) -> bool:
        """
        执行更新语句(INSERT, UPDATE, DELETE)
        
        Args:
            query: SQL语句
            params: 参数
        
        Returns:
            成功返回True，失败返回False
        """
        with self.get_cursor() as cursor:
            if cursor is None:
                return False
            
            try:
                if params:
                    cursor.execute(query, params)
                else:
                    cursor.execute(query)
                return True
            except Error as e:
                logger.error(f"执行更新失败: {e}")
                return False
    
    def execute_insert_many(self, query: str, data_list: List[tuple]) -> int:
        """
        批量插入数据
        
        Args:
            query: INSERT语句
            data_list: 数据列表
        
        Returns:
            插入的行数，失败返回-1
        """
        if not data_list:
            return 0
        
        with self.get_cursor() as cursor:
            if cursor is None:
                return -1
            
            try:
                cursor.executemany(query, data_list)
                return len(data_list)
            except Error as e:
                logger.error(f"批量插入失败: {e}")
                return -1
    
    def table_exists(self, table_name: str) -> bool:
        """检查表是否存在"""
        query = """
        SELECT COUNT(*) as count 
        FROM information_schema.tables 
        WHERE table_schema = %s AND table_name = %s
        """
        result = self.execute_query(
            query,
            (config.DB_NAME,
            table_name)
        )
        return result is not None and len(result) > 0 and result[0][0] > 0
    
    def close_pool(self):
        """关闭连接池"""
        if self._pool is not None:
            logger.info("数据库连接池已关闭")


db_manager = DatabaseManager()
