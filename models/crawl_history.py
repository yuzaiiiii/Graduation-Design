from utils import db_connection
from mysql.connector import Error


class CrawlHistory:
    """爬取历史模型"""

    @staticmethod
    def create_history(user_id, movie_url, movie_name, num_pages):
        """创建爬取历史"""
        conn = db_connection.get_connection()
        if not conn:
            return False

        try:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO crawl_history (user_id, movie_url, movie_name, num_pages) VALUES (%s, %s, %s, %s)",
                (user_id, movie_url, movie_name, num_pages)
            )
            conn.commit()
            return True
        except Error as e:
            from utils import logger
            logger.error(f"创建爬取历史错误: {e}")
            return False
        finally:
            if conn.is_connected():
                cursor.close()

    @staticmethod
    def get_user_history(user_id):
        """获取用户的爬取历史"""
        conn = db_connection.get_connection()
        if not conn:
            return []

        try:
            cursor = conn.cursor(dictionary=True)
            cursor.execute(
                "SELECT * FROM crawl_history WHERE user_id = %s ORDER BY crawl_time DESC",
                (user_id,)
            )
            history = cursor.fetchall()
            return history
        except Error as e:
            from utils import logger
            logger.error(f"获取爬取历史错误: {e}")
            return []
        finally:
            if conn.is_connected():
                cursor.close()
