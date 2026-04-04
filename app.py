from flask import Flask
from config import Config
from routes import auth_bp, main_bp
from utils import logger, db_connection
from mysql.connector import Error


app = Flask(__name__)
app.config.from_object(Config)

# 注册蓝图
app.register_blueprint(auth_bp)
app.register_blueprint(main_bp)


def init_database():
    """初始化数据库表"""
    conn = db_connection.get_connection()
    if conn is None:
        return

    try:
        cursor = conn.cursor()

        # 创建用户表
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

        # 创建爬取历史表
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


if __name__ == '__main__':
    # 初始化数据库
    init_database()

    # 启动应用
    app.run(debug=Config.DEBUG, port=Config.PORT, threaded=True)
