"""
数据库操作模块
"""
import re
from mysql.connector import Error
from database.connection import get_db_connection
from config.settings import Config
from logger.app_logger import logger


def init_database():
    """
    初始化数据库表
    """
    conn = get_db_connection()
    if conn is None:
        return

    try:
        cursor = conn.cursor()

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INT AUTO_INCREMENT PRIMARY KEY,
            username VARCHAR(50) NOT NULL UNIQUE,
            email VARCHAR(100) NOT NULL UNIQUE,
            password_hash VARCHAR(128) NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            last_login TIMESTAMP NULL
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS crawl_history (
            id INT AUTO_INCREMENT PRIMARY KEY,
            user_id INT NOT NULL,
            movie_url VARCHAR(255) NOT NULL,
            movie_name VARCHAR(255),
            num_pages INT NOT NULL,
            crawl_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
        """)

        conn.commit()
        logger.info("数据库表初始化成功")
    except Error as e:
        logger.error(f"数据库初始化错误: {e}")
    finally:
        if conn.is_connected():
            cursor.close()
            conn.close()


def create_database(connection, query):
    """
    创建数据库
    """
    cursor = connection.cursor()
    try:
        cursor.execute(query)
        logger.info("数据库创建成功")
    except Error as err:
        logger.error(f"创建数据库错误: {err}")


def execute_query(connection, query):
    """
    执行SQL查询
    """
    cursor = connection.cursor()
    try:
        cursor.execute(query)
        connection.commit()
        logger.info("查询执行成功")
    except Error as err:
        logger.error(f"查询执行错误: {err}")


def insert_data(connection, table_name, data):
    """
    批量插入数据
    """
    if not data:
        logger.warning("数据为空，无需插入数据库")
        return

    try:
        cursor = connection.cursor()
        columns = ', '.join(data[0].keys())
        placeholders = ', '.join(['%s'] * len(data[0]))
        insert_query = f"INSERT INTO {table_name} ({columns}) VALUES ({placeholders})"
        values = [tuple(row.values()) for row in data]
        cursor.executemany(insert_query, values)
        connection.commit()
        logger.info(f"成功插入 {len(data)} 条数据到 {table_name}")
    except Error as err:
        logger.error(f"插入数据错误: {err}")
        if data:
            logger.error(f"错误数据示例: {data[0]}")


def create_movie_table(connection, movie_name):
    """
    创建电影评论表
    """
    safe_movie_name = re.sub(r'[^\w\s]', '', movie_name).replace(' ', '_')[:50]
    table_name = f"reviews_{safe_movie_name}"

    create_table_query = f"""
    CREATE TABLE IF NOT EXISTS {table_name} (
      id INT AUTO_INCREMENT PRIMARY KEY,
      movie_name VARCHAR(255) NOT NULL,
      release_year VARCHAR(50) NOT NULL,
      total_score VARCHAR(50) NOT NULL,
      number_of_evaluators VARCHAR(50) NOT NULL,
      user_score VARCHAR(50) NOT NULL,
      comment_content TEXT NOT NULL,
      comment_time VARCHAR(50) NOT NULL,
      sentiment VARCHAR(10) NOT NULL,
      emotional_score FLOAT NOT NULL
    ) ENGINE = InnoDB;
    """

    execute_query(connection, create_table_query)
    logger.info(f"创建表: {table_name}")
    return table_name
