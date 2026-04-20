import time
import jieba
import pandas as pd
from DrissionPage import ChromiumPage
import re
from snownlp import SnowNLP
from wordcloud import WordCloud
import matplotlib.pyplot as plt
import os
import matplotlib.font_manager as fm
import mysql.connector
from mysql.connector import Error
import threading
import datetime
from flask import Flask, render_template, request, redirect, url_for, send_from_directory, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
import json
import requests
import functools
import time
import logging
from logging.handlers import RotatingFileHandler
from collections import Counter
import hashlib
import difflib

# 去重和水军检测配置
DEDUPLICATION_ENABLED = True  # 是否启用去重
SPAM_DETECTION_ENABLED = True  # 是否启用水军检测
SIMILARITY_THRESHOLD = 0.85  # 评论相似度阈值（0-1），超过此值视为相似评论
MAX_SPAM_COMMENTS_PER_USER = 5  # 单用户在短时间内最多允许的相似评论数
SPAM_TIME_WINDOW_MINUTES = 60  # 水军检测的时间窗口（分钟）

app = Flask(__name__)
app.secret_key = 'your_secret_key_here'  # 请替换为强密钥

# 全局变量存储电影名称
current_movie_name = ""


# 设置日志
def setup_logging():
    log_dir = os.path.join(os.getcwd(), 'logs')
    if not os.path.exists(log_dir):
        os.makedirs(log_dir)

    log_file = os.path.join(log_dir, 'app.log')

    # 创建日志记录器
    logger = logging.getLogger()
    logger.setLevel(logging.INFO)

    # 创建文件处理器
    file_handler = RotatingFileHandler(
        log_file, maxBytes=1024 * 1024 * 5, backupCount=5
    )
    file_handler.setLevel(logging.INFO)

    # 创建控制台处理器
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)

    # 创建格式化器
    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    file_handler.setFormatter(formatter)
    console_handler.setFormatter(formatter)

    # 添加处理器到记录器
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)

    return logger


# 初始化日志
logger = setup_logging()

# 数据库配置
DB_CONFIG = {
    'host': 'localhost',
    'user': 'root',
    'password': '123456',
    'database': 'movie_crawler_db'
}


# 初始化数据库连接
def get_db_connection():
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        return conn
    except Error as e:
        logger.error(f"数据库连接错误: {e}")
        return None


# 创建数据库表
def init_database():
    conn = get_db_connection()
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
            conn.close()


# 用户注册
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']
        confirm_password = request.form['confirm_password']

        # 验证输入
        if not username or not email or not password:
            flash('所有字段都必须填写', 'danger')
            return render_template('register.html')

        if password != confirm_password:
            flash('两次输入的密码不一致', 'danger')
            return render_template('register.html')

        if len(password) < 8:
            flash('密码长度至少需要8个字符', 'danger')
            return render_template('register.html')

        if not re.match(r'^[\w]{3,20}$', username):
            flash('用户名只能包含字母、数字和下划线，长度3-20个字符', 'danger')
            return render_template('register.html')

        # 检查用户名是否已存在
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE username = %s", (username,))
        existing_user = cursor.fetchone()

        if existing_user:
            flash('用户名已存在，请选择其他用户名', 'danger')
            conn.close()
            return render_template('register.html')

        # 检查邮箱是否已存在
        cursor.execute("SELECT * FROM users WHERE email = %s", (email,))
        existing_email = cursor.fetchone()

        if existing_email:
            flash('邮箱已被注册，请使用其他邮箱', 'danger')
            conn.close()
            return render_template('register.html')

        # 创建新用户
        password_hash = generate_password_hash(password)
        cursor.execute(
            "INSERT INTO users (username, email, password_hash) VALUES (%s, %s, %s)",
            (username, email, password_hash)
        )
        conn.commit()
        conn.close()

        flash('注册成功！请登录', 'success')
        return redirect(url_for('login'))

    return render_template('register.html')


# 用户登录
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        remember = 'remember' in request.form

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE username = %s", (username,))
        user = cursor.fetchone()
        conn.close()

        if user and check_password_hash(user['password_hash'], password):
            # 登录成功
            session['user_id'] = user['id']
            session['username'] = user['username']

            # 更新最后登录时间
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("UPDATE users SET last_login = CURRENT_TIMESTAMP WHERE id = %s", (user['id'],))
            conn.commit()
            conn.close()

            flash('登录成功！', 'success')
            return redirect(url_for('index'))
        else:
            flash('用户名或密码错误', 'danger')

    return render_template('login.html')


# 用户注销
@app.route('/logout')
def logout():
    session.pop('user_id', None)
    session.pop('username', None)
    flash('您已成功注销', 'success')
    return redirect(url_for('login'))


# 修复端点冲突的装饰器
def login_required(f):
    @functools.wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('请先登录', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)

    return decorated_function


# 更新后的index路由，需要登录
@app.route('/', methods=['GET', 'POST'])
@login_required
def index():
    global current_movie_name

    if request.method == 'POST':
        movie_url = request.form.get('movie_url')
        num_pages_str = request.form.get('num_pages')

        if not movie_url:
            return render_template('index.html', error="请输入电影网址")

        try:
            num_pages = int(num_pages_str)
            if num_pages <= 0:
                raise ValueError("页数必须是正整数")
            if num_pages > 50:
                num_pages = 50  # 限制最大页数为50
        except ValueError:
            return render_template('index.html', error="请输入有效的页数")

        # 保存爬取历史
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO crawl_history (user_id, movie_url, movie_name, num_pages) VALUES (%s, %s, %s, %s)",
                (session['user_id'], movie_url, "爬取中...", num_pages)
            )
            conn.commit()
            conn.close()
        except Error as e:
            logger.error(f"保存爬取历史错误: {e}")

        # 重置电影名称
        current_movie_name = ""

        run_crawler(movie_url, num_pages)
        return redirect(url_for('results'))

    return render_template('index.html', username=session.get('username', ''))


# 更新后的results路由，需要登录
@app.route('/results')
@login_required
def results():
    global current_movie_name
    timestamp = int(time.time())  # 生成时间戳防止缓存
    return render_template('results.html', timestamp=timestamp, movie_name=current_movie_name)


# 获取当前工作目录
current_dir = os.getcwd()
logger.info(f"当前工作目录: {current_dir}")

# 构建字体文件的绝对路径
font_path = os.path.join(current_dir, 'static', 'simhei.ttf')
logger.info(f"字体文件路径: {font_path}")

# 检查字体文件是否存在
if os.path.exists(font_path):
    try:
        prop = fm.FontProperties(fname=font_path)
        fm.fontManager.addfont(font_path)
        plt.rcParams['font.sans-serif'] = ['SimHei']  # 设置默认字体为SimHei
        plt.rcParams['axes.unicode_minus'] = False  # 解决负号显示问题
        logger.info("字体加载成功")
    except Exception as e:
        logger.error(f"字体加载失败: {e}")
else:
    logger.error(f"字体文件 {font_path} 未找到，请检查文件路径。")


def generate_comment_hash(comment_content, user_score=None, comment_time=None):
    """
    生成评论的哈希值，用于去重检测
    可以结合评论内容、评分和时间来生成更精确的哈希
    """
    try:
        # 清理评论内容，去除可能的随机字符
        cleaned_content = clean_text(comment_content)
        
        # 组合用于哈希的字符串
        hash_components = [cleaned_content]
        if user_score:
            hash_components.append(str(user_score))
        if comment_time:
            # 只保留日期部分，去除具体时间，提高去重的灵活性
            date_part = comment_time.split()[0] if ' ' in comment_time else comment_time[:10]
            hash_components.append(date_part)
        
        # 生成MD5哈希
        hash_string = '|'.join(hash_components)
        comment_hash = hashlib.md5(hash_string.encode('utf-8')).hexdigest()
        
        return comment_hash
    except Exception as e:
        logger.error(f"生成评论哈希失败: {e}")
        return None


def calculate_similarity(text1, text2):
    """
    计算两个文本的相似度
    使用SequenceMatcher算法
    """
    try:
        # 清理文本
        cleaned1 = clean_text(text1)
        cleaned2 = clean_text(text2)
        
        # 如果两个文本都为空，视为完全相似
        if not cleaned1 and not cleaned2:
            return 1.0
        
        # 如果其中一个为空，视为不相似
        if not cleaned1 or not cleaned2:
            return 0.0
        
        # 计算相似度
        similarity = difflib.SequenceMatcher(None, cleaned1, cleaned2).ratio()
        return similarity
    except Exception as e:
        logger.error(f"计算文本相似度失败: {e}")
        return 0.0


def is_same_user(comment1, comment2):
    """
    判断两个评论是否来自同一用户
    优先比较user_url，其次比较user_name
    """
    # 优先比较用户URL（最准确的用户标识）
    url1 = comment1.get('user_url', '').strip() if comment1.get('user_url') else ''
    url2 = comment2.get('user_url', '').strip() if comment2.get('user_url') else ''
    
    if url1 and url2 and url1 == url2:
        return True
    
    # 其次比较用户名
    name1 = comment1.get('user_name', '').strip() if comment1.get('user_name') else ''
    name2 = comment2.get('user_name', '').strip() if comment2.get('user_name') else ''
    
    if name1 and name2 and name1 == name2:
        return True
    
    return False


def is_same_date(comment1, comment2):
    """
    判断两个评论是否是同一日期发布的
    """
    try:
        # 提取日期部分
        date1 = comment1.get('comment_time', '')
        date2 = comment2.get('comment_time', '')
        
        # 只保留日期部分（YYYY-MM-DD）
        if ' ' in date1:
            date1 = date1.split()[0]
        else:
            date1 = date1[:10] if len(date1) >= 10 else date1
        
        if ' ' in date2:
            date2 = date2.split()[0]
        else:
            date2 = date2[:10] if len(date2) >= 10 else date2
        
        return date1 == date2
    except:
        return False


def is_duplicate_comment(comment_data, existing_comments):
    """
    检查评论是否为重复评论
    智能去重逻辑：
    1. 同一用户发布的相似评论 → 判定为重复评论
    2. 不同用户 + 同一日期 + 高相似度 → 可能是水军评论（标记但不跳过）
    3. 不同用户 + 不同日期 + 低相似度 → 不同评论
    
    :param comment_data: 待检查的评论数据
    :param existing_comments: 已存在的评论列表
    :return: (是否重复, 重复类型, 相似评论, 是否为水军)
    """
    if not DEDUPLICATION_ENABLED:
        return False, None, None, False
    
    try:
        # 生成当前评论的哈希
        current_hash = generate_comment_hash(
            comment_data['comment_content'],
            comment_data.get('user_score'),
            comment_data.get('comment_time')
        )
        
        # 用于记录可能的水军评论（不同用户但高度相似）
        potential_spam_comments = []
        
        # 检查每个已存在的评论
        for existing_comment in existing_comments:
            # 检查1: 哈希完全匹配（精确去重）
            if 'comment_hash' in existing_comment and existing_comment['comment_hash'] == current_hash:
                # 检查是否是同一用户
                if is_same_user(comment_data, existing_comment):
                    logger.info(f"发现完全重复评论（同一用户），哈希值: {current_hash}")
                    return True, 'exact_same_user', existing_comment, False
                else:
                    # 不同用户但哈希完全匹配，可能是水军
                    potential_spam_comments.append(existing_comment)
                    continue
            
            # 检查2: 计算文本相似度
            existing_content = existing_comment.get('comment_content', '')
            current_content = comment_data['comment_content']
            similarity = calculate_similarity(existing_content, current_content)
            
            if similarity >= SIMILARITY_THRESHOLD:
                # 检查是否是同一用户
                if is_same_user(comment_data, existing_comment):
                    # 同一用户的相似评论 → 判定为重复
                    logger.info(f"发现重复评论（同一用户相似内容），相似度: {similarity:.2f}")
                    return True, 'similar_same_user', existing_comment, False
                else:
                    # 不同用户的相似评论 → 检查是否是同一日期
                    if is_same_date(comment_data, existing_comment):
                        # 不同用户 + 同一日期 + 高相似度 → 可能是水军
                        potential_spam_comments.append(existing_comment)
        
        # 检查是否有足够的潜在水军评论
        if SPAM_DETECTION_ENABLED and len(potential_spam_comments) >= 2:
            # 不同用户在同一日期发布了多条高度相似评论 → 标记为水军
            logger.warning(f"检测到潜在水军行为: 与{len(potential_spam_comments)}条评论高度相似（不同用户同一日期）")
            return False, None, None, True
        
        return False, None, None, False
    except Exception as e:
        logger.error(f"检查重复评论失败: {e}")
        return False, None, None, False


def load_stop_words(stop_words_file):
    """加载自定义停用词库"""
    try:
        stop_words_path = os.path.join(current_dir, stop_words_file)
        if not os.path.exists(stop_words_path):
            logger.error(f"停用词库文件未找到: {stop_words_path}")
            return set()

        with open(stop_words_path, 'r', encoding='utf-8') as f:
            stopwords = set([line.strip() for line in f.readlines()])
            logger.info(f"加载了 {len(stopwords)} 个停用词")
            return stopwords
    except Exception as e:
        logger.error(f"加载停用词库时发生错误: {e}")
        return set()


def tokenize_and_remove_stopwords(text, stop_words):
    """分词并去除停用词"""
    try:
        words = jieba.lcut(text)
        filtered_words = [word for word in words if word not in stop_words and len(word) > 1]  # 去除单个字符的词
        return ' '.join(filtered_words)
    except Exception as e:
        logger.error(f"分词错误: {e}")
        return text


def clean_text(text):
    """清理文本数据"""
    try:
        # 去除HTML标签
        text = re.sub(r'<[^>]+>', '', text)
        # 去除特殊字符和标点符号
        text = re.sub(r'[^\w\s]', '', text)
        # 去除多余空白字符
        text = re.sub(r'\s+', ' ', text).strip()
        # 转换为小写
        text = text.lower()
        # 去除数字
        text = re.sub(r'\d+', '', text)
        return text
    except Exception as e:
        logger.error(f"文本清理错误: {e}")
        return text


def generate_wordcloud(text, output_filename='static/wordcloud.png'):
    """生成词云"""
    try:
        if not text.strip():
            logger.warning("评论内容为空，无法生成词云。")
            return

        output_path = os.path.join(current_dir, output_filename)
        wordcloud = WordCloud(
            font_path=font_path,
            width=800,
            height=400,
            background_color='white',
            max_words=200
        ).generate(text)

        plt.figure(figsize=(10, 5))
        plt.imshow(wordcloud, interpolation='bilinear')
        plt.axis('off')
        plt.tight_layout()
        plt.savefig(output_path, bbox_inches='tight', dpi=150)
        plt.close()
        logger.info(f"词云已保存至 {output_path}")
    except Exception as e:
        logger.error(f"生成词云失败: {e}")


def analyze_sentiment(comment):
    """分析评论的情感"""
    try:
        s = SnowNLP(comment)
        sentiment_score = s.sentiments
        return '正面' if sentiment_score >= 0.5 else '负面'
    except Exception as e:
        logger.error(f"情感分析失败: {e}")
        return '中性'


def plot_sentiment_distribution(df):
    """生成情感倾向分布图"""
    try:
        if df.empty or 'sentiment' not in df.columns:
            logger.warning("数据为空或缺少情感列，无法生成情感倾向分布图。")
            return

        sentiment_counts = df['sentiment'].value_counts()
        labels = sentiment_counts.index.tolist()
        sizes = sentiment_counts.values.tolist()
        colors = ['#66b3ff', '#ff9999', '#99ff99']  # 添加中性颜色

        plt.figure(figsize=(8, 8))
        plt.pie(sizes, labels=labels, colors=colors, autopct='%1.1f%%', startangle=140)
        plt.title('情感倾向分布')
        plt.axis('equal')

        output_path = os.path.join(current_dir, 'static/情感倾向分布饼图.png')
        plt.savefig(output_path, dpi=150)
        plt.close()
        logger.info(f"情感倾向分布图已保存至 {output_path}")
    except Exception as e:
        logger.error(f"生成情感分布图失败: {e}")


def plot_user_rating_distribution(df):
    """生成用户评分分布图"""
    try:
        if df.empty or 'user_score' not in df.columns:
            logger.warning("数据为空或缺少评分列，无法生成用户评分分布图。")
            return

        # 转换评分数据
        rating_map = {
            '力荐': 5,
            '推荐': 4,
            '还行': 3,
            '较差': 2,
            '很差': 1
        }

        df['rating_value'] = df['user_score'].map(rating_map).fillna(0)
        rating_counts = df['rating_value'].value_counts().sort_index()

        # 只保留有效评分
        rating_counts = rating_counts[rating_counts.index > 0]

        if rating_counts.empty:
            logger.warning("没有有效的评分数据")
            return

        plt.figure(figsize=(10, 6))
        rating_counts.plot(kind='bar', color=['#ff9999', '#66b3ff', '#99ff99', '#ffcc99', '#c2c2f0'])
        plt.xlabel('用户评分')
        plt.ylabel('评论数量')
        plt.title('用户评分分布')
        plt.xticks(ticks=range(len(rating_counts)),
                   labels=[f"{int(i)}星" for i in rating_counts.index],
                   rotation=0)
        plt.grid(axis='y', linestyle='--', alpha=0.7)
        plt.tight_layout()

        output_path = os.path.join(current_dir, 'static/用户评分分布柱状图.png')
        plt.savefig(output_path, dpi=150)
        plt.close()
        logger.info(f"用户评分分布图已保存至 {output_path}")
    except Exception as e:
        logger.error(f"生成评分分布图失败: {e}")


def create_database_connection(host_name, user_name, user_password, db_name=None):
    try:
        connection = mysql.connector.connect(
            host=host_name,
            user=user_name,
            passwd=user_password,
            database=db_name
        )
        logger.info(f"成功连接到数据库: {db_name}")
        return connection
    except Error as err:
        logger.error(f"数据库连接错误: {err}")
        return None


def create_database(connection, query):
    cursor = connection.cursor()
    try:
        cursor.execute(query)
        logger.info("数据库创建成功")
    except Error as err:
        logger.error(f"创建数据库错误: {err}")


def execute_query(connection, query):
    cursor = connection.cursor()
    try:
        cursor.execute(query)
        connection.commit()
        logger.info("查询执行成功")
    except Error as err:
        logger.error(f"查询执行错误: {err}")


def insert_data(connection, table_name, data):
    if not data:
        logger.warning("数据为空，无需插入数据库")
        return

    try:
        cursor = connection.cursor()
        # 获取列名
        columns = ', '.join(data[0].keys())
        # 创建占位符
        placeholders = ', '.join(['%s'] * len(data[0]))

        # 创建插入语句
        insert_query = f"INSERT INTO {table_name} ({columns}) VALUES ({placeholders})"

        # 准备数据
        values = [tuple(row.values()) for row in data]

        # 执行插入
        cursor.executemany(insert_query, values)
        connection.commit()
        logger.info(f"成功插入 {len(data)} 条数据到 {table_name}")
    except Error as err:
        logger.error(f"插入数据错误: {err}")
        if data:
            logger.error(f"错误数据示例: {data[0]}")


def create_movie_table(connection, movie_name):
    # 清理表名中的特殊字符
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
      user_url VARCHAR(500),
      user_name VARCHAR(255),
      comment_content TEXT NOT NULL,
      comment_time VARCHAR(50) NOT NULL,
      sentiment VARCHAR(10) NOT NULL,
      emotional_score FLOAT NOT NULL,
      comment_hash VARCHAR(32),
      is_duplicate TINYINT DEFAULT 0,
      duplicate_type VARCHAR(50),
      is_spam TINYINT DEFAULT 0,
      spam_reason VARCHAR(255),
      crawl_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
      INDEX idx_comment_hash (comment_hash),
      INDEX idx_user_url (user_url),
      INDEX idx_user_name (user_name),
      INDEX idx_is_duplicate (is_duplicate),
      INDEX idx_is_spam (is_spam)
    ) ENGINE = InnoDB;
    """

    execute_query(connection, create_table_query)
    logger.info(f"创建表: {table_name}")
    return table_name


def get_existing_comments(connection, table_name):
    """
    从数据库获取已存在的评论，用于去重检测
    """
    try:
        cursor = connection.cursor(dictionary=True)
        # 获取必要的字段用于去重检测，包括用户信息
        query = f"SELECT comment_content, user_score, comment_time, comment_hash, user_url, user_name FROM {table_name}"
        cursor.execute(query)
        existing_comments = cursor.fetchall()
        cursor.close()
        logger.info(f"从数据库获取了 {len(existing_comments)} 条已存在的评论用于去重检测")
        return existing_comments
    except Error as e:
        logger.error(f"获取已存在评论失败: {e}")
        return []


def get_user_comments(connection, table_name, user_identifier):
    """
    获取特定用户的历史评论，用于水军检测
    注意：由于豆瓣短评页面没有明确的用户ID，我们使用评论内容和时间的组合作为近似的用户标识
    """
    try:
        # 由于豆瓣短评页面没有明确的用户ID，我们暂时返回空列表
        # 在实际应用中，可以通过获取用户主页链接来唯一标识用户
        return []
    except Error as e:
        logger.error(f"获取用户评论失败: {e}")
        return []


def main(movie_url, num_pages):
    global current_movie_name
    logger.info(f"开始爬取: {movie_url} (页数: {num_pages})")

    # 加载自定义停用词库
    stop_words = load_stop_words('STOP_WORDS.txt')

    # 打开浏览器
    try:
        tab = ChromiumPage()
        tab.get(movie_url)
        tab.wait(2)
        logger.info("页面加载完成")
    except Exception as e:
        logger.error(f"浏览器初始化失败: {e}")
        return

    # 获取电影信息
    try:
        movie_name = tab.ele('x://*[@id="content"]/h1/span[1]').text
        movie_year = tab.ele('x://*[@id="content"]/h1/span[2]').text
        logger.info(f'电影名称: {movie_name} ({movie_year})')
        current_movie_name = f"{movie_name} ({movie_year})"
    except Exception as e:
        logger.error(f"获取电影信息失败: {e}")
        movie_name = "未知电影"
        movie_year = "未知年份"
        current_movie_name = "未知电影"

    try:
        movie_score = tab.ele('x://*[@id="interest_sectl"]/div[1]/div[2]/strong').text
        logger.info(f'豆瓣评分: {movie_score}')
    except Exception as e:
        logger.error(f"获取豆瓣评分失败: {e}")
        movie_score = "N/A"

    try:
        evaluators_count = tab.ele('x://*[@id="interest_sectl"]/div[1]/div[2]/div/div[2]/a/span').text
        logger.info(f'评价人数: {evaluators_count}')
    except Exception as e:
        logger.error(f"获取评价人数失败: {e}")
        evaluators_count = "N/A"

    # 获取电影ID
    try:
        url_ShortReview = tab.ele('x://*[@id="hot-comments"]/a').attr('href')
        parts = url_ShortReview.split('/')
        subject_index = parts.index('subject') if 'subject' in parts else -1

        if subject_index != -1 and len(parts) > subject_index + 1:
            movie_id = parts[subject_index + 1].split('?')[0].split('/')[0]
            logger.info(f"提取的电影ID: {movie_id}")
        else:
            logger.error("未找到有效的电影ID")
            movie_id = None
    except Exception as e:
        logger.error(f"获取短评链接失败: {e}")
        movie_id = None

    comments_list = []
    all_comments = ''

    if movie_id:
        for i in range(num_pages):
            try:
                start = i * 20
                page_url = f'https://movie.douban.com/subject/{movie_id}/comments?start={start}&limit=20&status=P&sort=new_score'
                logger.info(f"爬取页面: {page_url}")

                tab.get(page_url)
                tab.wait(2)

                comments = tab.eles('@class=comment')
                logger.info(f"找到 {len(comments)} 条评论")

                for tag_div in comments:
                    comment_data = process_comment(tag_div, stop_words, movie_name, movie_year, movie_score,
                                                   evaluators_count)
                    if comment_data:
                        comments_list.append(comment_data)
                        all_comments += comment_data['comment_content'] + ' '
            except Exception as e:
                logger.error(f"处理第 {i + 1} 页时出错: {e}")
                continue

    # 关闭浏览器
    try:
        tab.quit()
        logger.info("浏览器已关闭")
    except:
        pass

    # 处理爬取结果
    if comments_list:
        df = pd.DataFrame(comments_list)
        csv_path = os.path.join(current_dir, '豆瓣短评.csv')
        df.to_csv(csv_path, index=False, encoding='utf-8-sig')
        logger.info(f'数据保存成功: {csv_path}')

        # 存储到数据库（包含去重和水军检测）
        stats = save_to_database(df, movie_name)
        
        # 记录去重和水军检测的统计信息
        if stats:
            logger.info("=" * 50)
            logger.info("评论去重和水军检测统计信息:")
            logger.info(f"  总爬取评论数: {stats['total']}")
            logger.info(f"  重复评论数: {stats['duplicates']} (已跳过)")
            logger.info(f"  水军评论数: {stats['spam']} (已标记)")
            logger.info(f"  实际保存评论数: {stats['new']}")
            logger.info("=" * 50)
            
            # 如果有重复或水军评论，记录更详细的信息
            if stats['duplicates'] > 0:
                logger.info(f"检测到 {stats['duplicates']} 条重复评论，已自动跳过，避免重复存储")
            if stats['spam'] > 0:
                logger.warning(f"检测到 {stats['spam']} 条疑似水军评论，已标记处理")

        # 生成可视化图表
        generate_visualizations(df, all_comments)
    else:
        logger.warning("未抓取到任何评论数据")

    logger.info("爬取完成")


def process_comment(tag_div, stop_words, movie_name, movie_year, movie_score, evaluators_count):
    try:
        # 获取评论内容
        comment_content = tag_div.ele('@class=comment-content').text
        logger.debug(f"评论内容: {comment_content[:30]}...")

        # 获取用户信息（用户主页链接，用于唯一标识用户）
        user_url = None
        user_name = None
        try:
            # 尝试获取用户头像链接或用户名链接
            user_avatar = tag_div.ele('@class=avatar', timeout=0.5)
            if user_avatar:
                user_url = user_avatar.attr('href')
                # 从URL中提取用户名或用户ID
                if user_url:
                    # 豆瓣用户URL格式通常是: https://www.douban.com/people/用户ID/
                    parts = user_url.split('/')
                    if 'people' in parts:
                        people_index = parts.index('people')
                        if len(parts) > people_index + 1:
                            user_name = parts[people_index + 1]
        except:
            pass
        
        # 如果没有获取到用户URL，尝试从评论信息中获取
        if not user_url:
            try:
                # 尝试获取评论信息中的用户链接
                comment_info = tag_div.ele('@class=comment-info', timeout=0.5)
                if comment_info:
                    user_link = comment_info.ele('tag:a', timeout=0.5)
                    if user_link:
                        user_url = user_link.attr('href')
                        # 从URL中提取用户名或用户ID
                        if user_url:
                            parts = user_url.split('/')
                            if 'people' in parts:
                                people_index = parts.index('people')
                                if len(parts) > people_index + 1:
                                    user_name = parts[people_index + 1]
            except:
                pass

        # 获取用户评分
        try:
            user_rating = tag_div.ele('@class^=allstar', timeout=1).attr('title')
        except:
            user_rating = '未评'

        # 获取评论时间
        try:
            comment_time = tag_div.ele('@class=comment-time', timeout=1).text
        except:
            comment_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # 清理和分词
        cleaned_comments = clean_text(comment_content)
        tokenized_comments = tokenize_and_remove_stopwords(cleaned_comments, stop_words)

        # 情感分析
        sentiment = analyze_sentiment(tokenized_comments)

        # 情感评分（使用SnowNLP）
        try:
            s = SnowNLP(tokenized_comments)
            emotional_score = s.sentiments
        except:
            emotional_score = 0.5

        return {
            'movie_name': movie_name,
            'release_year': movie_year,
            'total_score': f"{movie_score}分",
            'number_of_evaluators': f"{evaluators_count}人已评价",
            'user_score': user_rating,
            'user_url': user_url,
            'user_name': user_name,
            'comment_content': tokenized_comments,
            'comment_time': comment_time,
            'sentiment': sentiment,
            'emotional_score': emotional_score
        }
    except Exception as e:
        logger.error(f"处理评论失败: {e}")
        return None


def save_to_database(df, movie_name):
    # 数据库配置
    db_host = "localhost"
    db_user = "root"
    db_password = "123456"
    db_name = "douban_reviews"

    # 创建数据库连接
    connection = create_database_connection(db_host, db_user, db_password)
    if not connection:
        return

    # 创建数据库（如果不存在）
    create_db_query = f"CREATE DATABASE IF NOT EXISTS {db_name}"
    create_database(connection, create_db_query)

    # 重新连接到新数据库
    connection = create_database_connection(db_host, db_user, db_password, db_name)
    if not connection:
        return

    # 创建表
    table_name = create_movie_table(connection, movie_name)

    # 获取已存在的评论用于去重检测
    existing_comments = get_existing_comments(connection, table_name)

    # 将DataFrame转换为字典列表
    all_comments = df.to_dict('records')
    
    # 统计信息
    total_comments = len(all_comments)
    duplicate_count = 0
    spam_count = 0
    new_comments = []
    
    logger.info(f"开始处理 {total_comments} 条评论，进行去重和水军检测...")
    
    # 处理每条评论
    for comment_data in all_comments:
        # 生成评论哈希
        comment_hash = generate_comment_hash(
            comment_data['comment_content'],
            comment_data.get('user_score'),
            comment_data.get('comment_time')
        )
        comment_data['comment_hash'] = comment_hash
        
        # 初始化去重和水军标记
        comment_data['is_duplicate'] = 0
        comment_data['duplicate_type'] = None
        comment_data['is_spam'] = 0
        comment_data['spam_reason'] = None
        
        # 检查是否为重复评论或水军评论（使用统一的检测逻辑）
        is_duplicate, duplicate_type, similar_comment, is_spam = is_duplicate_comment(
            comment_data, existing_comments + new_comments
        )
        
        # 处理重复评论
        if is_duplicate:
            duplicate_count += 1
            comment_data['is_duplicate'] = 1
            comment_data['duplicate_type'] = duplicate_type
            logger.info(f"跳过重复评论 ({duplicate_type}): {comment_data['comment_content'][:50]}...")
            continue
        
        # 处理水军评论（标记但不跳过）
        if is_spam:
            spam_count += 1
            comment_data['is_spam'] = 1
            comment_data['spam_reason'] = "不同用户同一日期发布高度相似评论"
        
        # 添加到新评论列表
        new_comments.append(comment_data)
    
    # 输出统计信息
    logger.info(f"评论处理完成: 总计 {total_comments} 条")
    logger.info(f"  - 重复评论: {duplicate_count} 条 (已跳过)")
    logger.info(f"  - 水军评论: {spam_count} 条 (已标记)")
    logger.info(f"  - 新增评论: {len(new_comments)} 条")
    
    # 插入非重复的评论到数据库
    if new_comments:
        insert_data(connection, table_name, new_comments)
    else:
        logger.warning("没有新的评论需要插入数据库")

    # 关闭连接
    connection.close()
    
    # 返回统计信息
    return {
        'total': total_comments,
        'duplicates': duplicate_count,
        'spam': spam_count,
        'new': len(new_comments)
    }


def generate_visualizations(df, all_comments):
    # 生成词云
    generate_wordcloud(all_comments, 'static/wordcloud.png')

    # 生成情感分布图
    plot_sentiment_distribution(df)

    # 生成评分分布图
    plot_user_rating_distribution(df)

    # 生成评论时间趋势图
    plot_comment_time_trend(df)

    # 生成情感评分分布直方图
    plot_emotional_score_distribution(df)

    # 生成词频条形图
    plot_word_frequency_bar(all_comments)


def run_crawler(movie_url, num_pages):
    thread = threading.Thread(target=lambda: main(movie_url, num_pages))
    thread.start()
    logger.info(f"启动爬虫线程: {movie_url}")


@app.route('/static/<path:filename>')
def static_files(filename):
    return send_from_directory('static', filename)


# 百度API相关
def get_baidu_token():
    url_token = "https://aip.baidubce.com/oauth/2.0/token?grant_type=client_credentials&client_id=ZllqfGQrCtufKKEVwKZl7qhV&client_secret=gLUrIcrSSt2Et8bJx9nyVqZL1YV4tjGX"
    headers = {'Content-Type': 'application/json', 'Accept': 'application/json'}

    try:
        response = requests.post(url_token, headers=headers)
        response.raise_for_status()
        token_data = response.json()
        return token_data.get('access_token', '')
    except Exception as e:
        logger.error(f"获取百度API token失败: {e}")
        return ''


def text_mark(text, mytoken):
    """使用百度API进行情感分析"""
    if not mytoken:
        logger.warning("百度API token无效")
        return 0.5

    url = 'https://aip.baidubce.com/rpc/2.0/nlp/v1/sentiment_classify?charset=UTF-8&access_token=' + mytoken
    payload = json.dumps({"text": text})

    try:
        response = requests.post(url, data=payload, headers={'Content-Type': 'application/json'})
        response.raise_for_status()
        result = response.json()

        if 'items' in result and result['items']:
            return result['items'][0]['positive_prob']
        else:
            logger.warning(f"情感分析API返回异常: {result}")
            return 0.5
    except Exception as e:
        logger.error(f"情感分析API请求失败: {e}")
        return 0.5


def plot_comment_time_trend(df):
    """生成评论时间趋势图"""
    try:
        if df.empty or 'comment_time' not in df.columns:
            logger.warning("数据为空或缺少评论时间列，无法生成评论时间趋势图。")
            return

        # 转换日期格式并提取月份
        df['date'] = pd.to_datetime(df['comment_time'].str.extract(r'(\d{4}-\d{2}-\d{2})')[0])
        df['month'] = df['date'].dt.to_period('M')

        # 按月统计评论数量
        monthly_counts = df.groupby('month').size()

        if monthly_counts.empty:
            logger.warning("没有有效的评论时间数据")
            return

        # 绘制折线图
        plt.figure(figsize=(12, 6))
        monthly_counts.plot(kind='line', marker='o', color='#1f77b4', linewidth=2)
        plt.title('评论时间趋势')
        plt.xlabel('时间')
        plt.ylabel('评论数量')
        plt.grid(True, linestyle='--', alpha=0.7)
        plt.tight_layout()

        output_path = os.path.join(current_dir, 'static/评论时间趋势图.png')
        plt.savefig(output_path, dpi=150)
        plt.close()
        logger.info(f"评论时间趋势图已保存至 {output_path}")
    except Exception as e:
        logger.error(f"生成评论时间趋势图失败: {e}")


def plot_emotional_score_distribution(df):
    """生成情感评分分布直方图"""
    try:
        if df.empty or 'emotional_score' not in df.columns:
            logger.warning("数据为空或缺少情感评分列，无法生成情感评分分布图。")
            return

        # 绘制直方图
        plt.figure(figsize=(10, 6))
        plt.hist(df['emotional_score'], bins=20, color='#66b3ff', edgecolor='black', alpha=0.7)
        plt.title('情感评分分布')
        plt.xlabel('情感评分 (0-1)')
        plt.ylabel('评论数量')
        plt.grid(axis='y', linestyle='--', alpha=0.7)
        plt.tight_layout()

        output_path = os.path.join(current_dir, 'static/情感评分分布直方图.png')
        plt.savefig(output_path, dpi=150)
        plt.close()
        logger.info(f"情感评分分布直方图已保存至 {output_path}")
    except Exception as e:
        logger.error(f"生成情感评分分布图失败: {e}")


def plot_word_frequency_bar(text):
    """生成词频条形图"""
    try:
        if not text.strip():
            logger.warning("文本内容为空，无法生成词频条形图。")
            return

        # 分词并统计词频
        words = jieba.lcut(text)
        word_counts = Counter(words)

        # 过滤停用词和单个字符
        filtered_counts = {word: count for word, count in word_counts.items()
                           if len(word) > 1 and not word.isdigit()}

        # 取前20个高频词
        top_words = sorted(filtered_counts.items(), key=lambda x: x[1], reverse=True)[:20]

        if not top_words:
            logger.warning("没有足够的高频词生成词频图")
            return

        words, counts = zip(*top_words)

        # 绘制条形图
        plt.figure(figsize=(12, 8))
        plt.barh(words, counts, color='#ff9999')
        plt.title('高频词TOP20')
        plt.xlabel('出现次数')
        plt.ylabel('词语')
        plt.gca().invert_yaxis()  # 反转Y轴使最高频词在顶部
        plt.grid(axis='x', linestyle='--', alpha=0.7)
        plt.tight_layout()

        output_path = os.path.join(current_dir, 'static/高频词TOP20条形图.png')
        plt.savefig(output_path, dpi=150, bbox_inches='tight')
        plt.close()
        logger.info(f"高频词TOP20条形图已保存至 {output_path}")
    except Exception as e:
        logger.error(f"生成词频条形图失败: {e}")


if __name__ == '__main__':
    # 初始化数据库
    init_database()

    # 获取百度API token
    mytoken = get_baidu_token()

    # 启动应用
    app.run(debug=True, port=5000, threaded=True)