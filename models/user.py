from utils import db_connection
from mysql.connector import Error


class User:
    """用户模型"""

    @staticmethod
    def create_user(username, email, password_hash):
        """创建新用户"""
        conn = db_connection.get_connection()
        if not conn:
            return False

        try:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO users (username, email, password_hash) VALUES (%s, %s, %s)",
                (username, email, password_hash)
            )
            conn.commit()
            return True
        except Error as e:
            from utils import logger
            logger.error(f"创建用户错误: {e}")
            return False
        finally:
            if conn.is_connected():
                cursor.close()

    @staticmethod
    def get_user_by_username(username):
        """根据用户名获取用户"""
        conn = db_connection.get_connection()
        if not conn:
            return None

        try:
            cursor = conn.cursor(dictionary=True)
            cursor.execute("SELECT * FROM users WHERE username = %s", (username,))
            user = cursor.fetchone()
            return user
        except Error as e:
            from utils import logger
            logger.error(f"获取用户错误: {e}")
            return None
        finally:
            if conn.is_connected():
                cursor.close()

    @staticmethod
    def get_user_by_email(email):
        """根据邮箱获取用户"""
        conn = db_connection.get_connection()
        if not conn:
            return None

        try:
            cursor = conn.cursor(dictionary=True)
            cursor.execute("SELECT * FROM users WHERE email = %s", (email,))
            user = cursor.fetchone()
            return user
        except Error as e:
            from utils import logger
            logger.error(f"获取用户错误: {e}")
            return None
        finally:
            if conn.is_connected():
                cursor.close()

    @staticmethod
    def update_last_login(user_id):
        """更新用户最后登录时间"""
        conn = db_connection.get_connection()
        if not conn:
            return False

        try:
            cursor = conn.cursor()
            cursor.execute("UPDATE users SET last_login = CURRENT_TIMESTAMP WHERE id = %s", (user_id,))
            conn.commit()
            return True
        except Error as e:
            from utils import logger
            logger.error(f"更新最后登录时间错误: {e}")
            return False
        finally:
            if conn.is_connected():
                cursor.close()
