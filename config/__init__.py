# 应用配置
class Config:
    SECRET_KEY = 'your_secret_key_here'  # 请替换为强密钥
    DEBUG = True
    PORT = 5000

# 数据库配置
DB_CONFIG = {
    'host': 'localhost',
    'user': 'root',
    'password': '123456',
    'database': 'movie_crawler_db'
}

# 豆瓣评论数据库配置
DOUBAN_DB_CONFIG = {
    'host': 'localhost',
    'user': 'root',
    'password': '123456',
    'database': 'douban_reviews'
}

# 百度API配置
BAIDU_API_CONFIG = {
    'client_id': 'ZllqfGQrCtufKKEVwKZl7qhV',
    'client_secret': 'gLUrIcrSSt2Et8bJx9nyVqZL1YV4tjGX'
}
