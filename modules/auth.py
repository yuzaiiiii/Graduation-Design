"""
用户认证模块
"""
import re
import functools
from flask import session, flash, redirect, url_for
from werkzeug.security import generate_password_hash, check_password_hash
from database.connection import get_db_connection
from logger.app_logger import logger


def register_user(username, email, password):
    """
    用户注册
    """
    if not username or not email or not password:
        return False, "所有字段都必须填写"

    if len(password) < 8:
        return False, "密码长度至少需要8个字符"

    if not re.match(r'^[\w]{3,20}$', username):
        return False, "用户名只能包含字母、数字和下划线，长度3-20个字符"

    conn = get_db_connection()
    if conn is None:
        return False, "数据库连接失败"

    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE username = %s", (username,))
        existing_user = cursor.fetchone()

        if existing_user:
            conn.close()
            return False, "用户名已存在，请选择其他用户名"

        cursor.execute("SELECT * FROM users WHERE email = %s", (email,))
        existing_email = cursor.fetchone()

        if existing_email:
            conn.close()
            return False, "邮箱已被注册，请使用其他邮箱"

        password_hash = generate_password_hash(password)
        cursor.execute(
            "INSERT INTO users (username, email, password_hash) VALUES (%s, %s, %s)",
            (username, email, password_hash)
        )
        conn.commit()
        conn.close()
        logger.info(f"用户注册成功: {username}")
        return True, "注册成功"
    except Exception as e:
        logger.error(f"用户注册失败: {e}")
        conn.close()
        return False, "注册失败"


def login_user(username, password):
    """
    用户登录
    """
    conn = get_db_connection()
    if conn is None:
        return False, "数据库连接失败"

    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE username = %s", (username,))
        user = cursor.fetchone()
        conn.close()

        if user and check_password_hash(user['password_hash'], password):
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("UPDATE users SET last_login = CURRENT_TIMESTAMP WHERE id = %s", (user['id'],))
            conn.commit()
            conn.close()
            logger.info(f"用户登录成功: {username}")
            return True, user
        else:
            return False, "用户名或密码错误"
    except Exception as e:
        logger.error(f"用户登录失败: {e}")
        conn.close()
        return False, "登录失败"


def logout_user():
    """
    用户登出
    """
    session.pop('user_id', None)
    session.pop('username', None)
    logger.info("用户登出成功")


def login_required(f):
    """
    登录验证装饰器
    """
    @functools.wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('请先登录', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function
