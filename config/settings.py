"""
配置管理模块
"""
import os


class Config:
    """
    应用配置类
    """
    # 数据库配置
    DB_CONFIG = {
        'host': 'localhost',
        'user': 'root',
        'password': '123456',
        'database': 'movie_crawler_db'
    }

    # 爬虫数据库配置
    CRAWLER_DB_CONFIG = {
        'host': 'localhost',
        'user': 'root',
        'password': '123456',
        'database': 'douban_reviews'
    }

    # Flask配置
    SECRET_KEY = 'your_secret_key_here'
    DEBUG = True
    PORT = 5000

    # 文件路径配置
    BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    STATIC_DIR = os.path.join(BASE_DIR, 'static')
    TEMPLATES_DIR = os.path.join(BASE_DIR, 'templates')
    LOGS_DIR = os.path.join(BASE_DIR, 'logs')
    STOP_WORDS_FILE = os.path.join(BASE_DIR, 'STOP_WORDS.txt')
    FONT_PATH = os.path.join(STATIC_DIR, 'simhei.ttf')
    CSV_FILE_PATH = os.path.join(BASE_DIR, '豆瓣短评.csv')

    # 爬虫配置
    MAX_PAGES = 50

    # 百度API配置
    BAIDU_API_CONFIG = {
        'client_id': 'ZllqfGQrCtufKKEVwKZl7qhV',
        'client_secret': 'gLUrIcrSSt2Et8bJx9nyVqZL1YV4tjGX'
    }
