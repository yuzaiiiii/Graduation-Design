"""
电影评论爬虫与情感分析系统
重构版本 - 改进安全性、稳定性和代码质量

主要改进：
1. 使用环境变量管理敏感信息
2. 使用数据库连接池提高性能
3. 添加重试机制、随机延迟增强爬虫稳定性
4. 改进元素定位方式，减少XPath依赖
5. 移除全局变量，使用更安全的方式管理状态
6. 添加类型注解
"""
import time
import jieba
import pandas as pd
import re
import os
import logging
import threading
import datetime
import json
import functools
from typing import Optional, Dict, List, Any, Tuple
from collections import Counter

from DrissionPage import ChromiumPage
from snownlp import SnowNLP
from wordcloud import WordCloud
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
from flask import Flask, render_template, request, redirect, url_for, send_from_directory, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
import requests

from config import config
from db_manager import db_manager
from crawler_utils import (
    with_retry,
    RetryPolicy,
    crawler_delay,
    user_agent_rotator,
    DoubanElementLocator
)


class AppState:
    """应用状态管理类，替代全局变量"""
    
    _instance = None
    _lock = threading.Lock()
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        self._current_movie_name: Optional[str] = None
        self._crawl_in_progress: bool = False
        self._crawl_lock = threading.Lock()
    
    @property
    def current_movie_name(self) -> Optional[str]:
        return self._current_movie_name
    
    @current_movie_name.setter
    def current_movie_name(self, value: str):
        with self._lock:
            self._current_movie_name = value
    
    def start_crawl(self) -> bool:
        with self._crawl_lock:
            if self._crawl_in_progress:
                return False
            self._crawl_in_progress = True
            return True
    
    def end_crawl(self):
        with self._crawl_lock:
            self._crawl_in_progress = False
    
    @property
    def is_crawling(self) -> bool:
        return self._crawl_in_progress


app_state = AppState()


def setup_logging() -> logging.Logger:
    """
    配置日志系统
    
    Returns:
        配置好的日志记录器
    """
    log_dir = os.path.join(os.getcwd(), 'logs')
    if not os.path.exists(log_dir):
        os.makedirs(log_dir)

    log_file = os.path.join(log_dir, 'app.log')

    logger = logging.getLogger()
    logger.setLevel(logging.INFO)
    
    if logger.handlers:
        logger.handlers.clear()

    from logging.handlers import RotatingFileHandler
    file_handler = RotatingFileHandler(
        log_file, maxBytes=1024 * 1024 * 5, backupCount=5, encoding='utf-8'
    )
    file_handler.setLevel(logging.INFO)

    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)

    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    file_handler.setFormatter(formatter)
    console_handler.setFormatter(formatter)

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)

    return logger


logger = setup_logging()


def validate_production_config():
    """验证生产环境配置"""
    warnings = config.validate_production()
    for warning in warnings:
        logger.warning(f"配置警告: {warning}")


validate_production_config()

app = Flask(__name__)
app.secret_key = config.FLASK_SECRET_KEY


current_dir = os.getcwd()
logger.info(f"当前工作目录: {current_dir}")

font_path = os.path.join(current_dir, 'static', 'simhei.ttf')
logger.info(f"字体文件路径: {font_path}")

if os.path.exists(font_path):
    try:
        prop = fm.FontProperties(fname=font_path)
        fm.fontManager.addfont(font_path)
        plt.rcParams['font.sans-serif'] = ['SimHei']
        plt.rcParams['axes.unicode_minus'] = False
        logger.info("字体加载成功")
    except Exception as e:
        logger.error(f"字体加载失败: {e}")
else:
    logger.error(f"字体文件 {font_path} 未找到，请检查文件路径。")


def init_database():
    """初始化数据库表"""
    create_users_table = """
    CREATE TABLE IF NOT EXISTS users (
        id INT AUTO_INCREMENT PRIMARY KEY,
        username VARCHAR(50) NOT NULL UNIQUE,
        email VARCHAR(100) NOT NULL UNIQUE,
        password_hash VARCHAR(128) NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        last_login TIMESTAMP NULL
    ) ENGINE=InnoDB;
    """
    
    create_crawl_history_table = """
    CREATE TABLE IF NOT EXISTS crawl_history (
        id INT AUTO_INCREMENT PRIMARY KEY,
        user_id INT NOT NULL,
        movie_url VARCHAR(255) NOT NULL,
        movie_name VARCHAR(255),
        num_pages INT NOT NULL,
        crawl_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id)
    ) ENGINE=InnoDB;
    """
    
    if db_manager.execute_update(create_users_table):
        logger.info("用户表初始化成功")
    
    if db_manager.execute_update(create_crawl_history_table):
        logger.info("爬取历史表初始化成功")


@app.route('/register', methods=['GET', 'POST'])
def register():
    """用户注册"""
    if request.method == 'POST':
        username = request.form.get('username', '')
        email = request.form.get('email', '')
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')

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

        check_user_query = "SELECT * FROM users WHERE username = %s"
        existing_user = db_manager.execute_query(check_user_query, (username,), dictionary=True)
        
        if existing_user:
            flash('用户名已存在，请选择其他用户名', 'danger')
            return render_template('register.html')

        check_email_query = "SELECT * FROM users WHERE email = %s"
        existing_email = db_manager.execute_query(check_email_query, (email,), dictionary=True)
        
        if existing_email:
            flash('邮箱已被注册，请使用其他邮箱', 'danger')
            return render_template('register.html')

        password_hash = generate_password_hash(password)
        insert_query = """
        INSERT INTO users (username, email, password_hash) 
        VALUES (%s, %s, %s)
        """
        
        if db_manager.execute_update(insert_query, (username, email, password_hash)):
            flash('注册成功！请登录', 'success')
            return redirect(url_for('login'))
        else:
            flash('注册失败，请稍后重试', 'danger')

    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    """用户登录"""
    if request.method == 'POST':
        username = request.form.get('username', '')
        password = request.form.get('password', '')

        query = "SELECT * FROM users WHERE username = %s"
        users = db_manager.execute_query(query, (username,), dictionary=True)
        
        if users and len(users) > 0:
            user = users[0]
            if check_password_hash(user['password_hash'], password):
                session['user_id'] = user['id']
                session['username'] = user['username']

                update_query = "UPDATE users SET last_login = CURRENT_TIMESTAMP WHERE id = %s"
                db_manager.execute_update(update_query, (user['id'],))

                flash('登录成功！', 'success')
                return redirect(url_for('index'))

        flash('用户名或密码错误', 'danger')

    return render_template('login.html')


@app.route('/logout')
def logout():
    """用户注销"""
    session.pop('user_id', None)
    session.pop('username', None)
    flash('您已成功注销', 'success')
    return redirect(url_for('login'))


def login_required(f):
    """登录验证装饰器"""
    @functools.wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('请先登录', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)

    return decorated_function


@app.route('/', methods=['GET', 'POST'])
@login_required
def index():
    """首页 - 爬取任务提交"""
    if request.method == 'POST':
        movie_url = request.form.get('movie_url', '')
        num_pages_str = request.form.get('num_pages', '1')

        if not movie_url:
            return render_template('index.html', error="请输入电影网址")

        try:
            num_pages = int(num_pages_str)
            if num_pages <= 0:
                raise ValueError("页数必须是正整数")
            if num_pages > config.MAX_PAGES:
                num_pages = config.MAX_PAGES
        except ValueError:
            return render_template('index.html', error="请输入有效的页数")

        if not app_state.start_crawl():
            return render_template('index.html', error="当前有爬取任务正在进行，请稍后再试")

        try:
            insert_history_query = """
            INSERT INTO crawl_history (user_id, movie_url, movie_name, num_pages) 
            VALUES (%s, %s, %s, %s)
            """
            db_manager.execute_update(
                insert_history_query,
                (session['user_id'], movie_url, "爬取中...", num_pages)
            )
        except Exception as e:
            logger.error(f"保存爬取历史错误: {e}")

        app_state.current_movie_name = ""

        run_crawler(movie_url, num_pages)
        return redirect(url_for('results'))

    return render_template('index.html', username=session.get('username', ''))


@app.route('/results')
@login_required
def results():
    """结果展示页面"""
    timestamp = int(time.time())
    return render_template(
        'results.html', 
        timestamp=timestamp, 
        movie_name=app_state.current_movie_name
    )


@app.route('/static/<path:filename>')
def static_files(filename: str):
    """静态文件服务"""
    return send_from_directory('static', filename)


def load_stop_words(stop_words_file: str) -> set:
    """
    加载自定义停用词库
    
    Args:
        stop_words_file: 停用词文件路径
    
    Returns:
        停用词集合
    """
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


def tokenize_and_remove_stopwords(text: str, stop_words: set) -> str:
    """
    分词并去除停用词
    
    Args:
        text: 原始文本
        stop_words: 停用词集合
    
    Returns:
        处理后的文本
    """
    try:
        words = jieba.lcut(text)
        filtered_words = [word for word in words if word not in stop_words and len(word) > 1]
        return ' '.join(filtered_words)
    except Exception as e:
        logger.error(f"分词错误: {e}")
        return text


def clean_text(text: str) -> str:
    """
    清理文本数据
    
    Args:
        text: 原始文本
    
    Returns:
        清理后的文本
    """
    try:
        text = re.sub(r'<[^>]+>', '', text)
        text = re.sub(r'[^\w\s]', '', text)
        text = re.sub(r'\s+', ' ', text).strip()
        text = text.lower()
        text = re.sub(r'\d+', '', text)
        return text
    except Exception as e:
        logger.error(f"文本清理错误: {e}")
        return text


def generate_wordcloud(text: str, output_filename: str = 'static/wordcloud.png'):
    """
    生成词云
    
    Args:
        text: 文本内容
        output_filename: 输出文件名
    """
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


def analyze_sentiment(comment: str) -> str:
    """
    分析评论的情感
    
    Args:
        comment: 评论文本
    
    Returns:
        情感标签：'正面'/'负面'/'中性'
    """
    try:
        s = SnowNLP(comment)
        sentiment_score = s.sentiments
        return '正面' if sentiment_score >= 0.5 else '负面'
    except Exception as e:
        logger.error(f"情感分析失败: {e}")
        return '中性'


def plot_sentiment_distribution(df: pd.DataFrame):
    """
    生成情感倾向分布图
    
    Args:
        df: 包含情感列的DataFrame
    """
    try:
        if df.empty or 'sentiment' not in df.columns:
            logger.warning("数据为空或缺少情感列，无法生成情感倾向分布图。")
            return

        sentiment_counts = df['sentiment'].value_counts()
        labels = sentiment_counts.index.tolist()
        sizes = sentiment_counts.values.tolist()
        colors = ['#66b3ff', '#ff9999', '#99ff99']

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


def plot_user_rating_distribution(df: pd.DataFrame):
    """
    生成用户评分分布图
    
    Args:
        df: 包含用户评分的DataFrame
    """
    try:
        if df.empty or 'user_score' not in df.columns:
            logger.warning("数据为空或缺少评分列，无法生成用户评分分布图。")
            return

        rating_map = {
            '力荐': 5,
            '推荐': 4,
            '还行': 3,
            '较差': 2,
            '很差': 1
        }

        df['rating_value'] = df['user_score'].map(rating_map).fillna(0)
        rating_counts = df['rating_value'].value_counts().sort_index()

        rating_counts = rating_counts[rating_counts.index > 0]

        if rating_counts.empty:
            logger.warning("没有有效的评分数据")
            return

        plt.figure(figsize=(10, 6))
        rating_counts.plot(kind='bar', color=['#ff9999', '#66b3ff', '#99ff99', '#ffcc99', '#c2c2f0'])
        plt.xlabel('用户评分')
        plt.ylabel('评论数量')
        plt.title('用户评分分布')
        plt.xticks(
            ticks=range(len(rating_counts)),
            labels=[f"{int(i)}星" for i in rating_counts.index],
            rotation=0
        )
        plt.grid(axis='y', linestyle='--', alpha=0.7)
        plt.tight_layout()

        output_path = os.path.join(current_dir, 'static/用户评分分布柱状图.png')
        plt.savefig(output_path, dpi=150)
        plt.close()
        logger.info(f"用户评分分布图已保存至 {output_path}")
    except Exception as e:
        logger.error(f"生成评分分布图失败: {e}")


def get_baidu_token() -> Optional[str]:
    """
    获取百度API Token
    
    Returns:
        Token字符串，失败返回None
    """
    token_url = config.get_baidu_token_url()
    if not token_url:
        logger.info("百度API未配置，跳过Token获取")
        return None

    headers = {'Content-Type': 'application/json', 'Accept': 'application/json'}

    try:
        response = requests.post(token_url, headers=headers, timeout=10)
        response.raise_for_status()
        token_data = response.json()
        return token_data.get('access_token', '')
    except Exception as e:
        logger.error(f"获取百度API token失败: {e}")
        return ''


def text_mark(text: str, mytoken: str) -> float:
    """
    使用百度API进行情感分析
    
    Args:
        text: 文本内容
        mytoken: 百度API Token
    
    Returns:
        正面概率值
    """
    if not mytoken:
        logger.warning("百度API token无效")
        return 0.5

    url = 'https://aip.baidubce.com/rpc/2.0/nlp/v1/sentiment_classify?charset=UTF-8&access_token=' + mytoken
    payload = json.dumps({"text": text})

    try:
        response = requests.post(url, data=payload, headers={'Content-Type': 'application/json'}, timeout=10)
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


def plot_comment_time_trend(df: pd.DataFrame):
    """
    生成评论时间趋势图
    
    Args:
        df: 包含评论时间的DataFrame
    """
    try:
        if df.empty or 'comment_time' not in df.columns:
            logger.warning("数据为空或缺少评论时间列，无法生成评论时间趋势图。")
            return

        df['date'] = pd.to_datetime(df['comment_time'].str.extract(r'(\d{4}-\d{2}-\d{2})')[0])
        df['month'] = df['date'].dt.to_period('M')

        monthly_counts = df.groupby('month').size()

        if monthly_counts.empty:
            logger.warning("没有有效的评论时间数据")
            return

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


def plot_emotional_score_distribution(df: pd.DataFrame):
    """
    生成情感评分分布直方图
    
    Args:
        df: 包含情感评分的DataFrame
    """
    try:
        if df.empty or 'emotional_score' not in df.columns:
            logger.warning("数据为空或缺少情感评分列，无法生成情感评分分布图。")
            return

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


def plot_word_frequency_bar(text: str):
    """
    生成词频条形图
    
    Args:
        text: 文本内容
    """
    try:
        if not text.strip():
            logger.warning("文本内容为空，无法生成词频条形图。")
            return

        words = jieba.lcut(text)
        word_counts = Counter(words)

        filtered_counts = {word: count for word, count in word_counts.items()
                           if len(word) > 1 and not word.isdigit()}

        top_words = sorted(filtered_counts.items(), key=lambda x: x[1], reverse=True)[:20]

        if not top_words:
            logger.warning("没有足够的高频词生成词频图")
            return

        words_list, counts_list = zip(*top_words)

        plt.figure(figsize=(12, 8))
        plt.barh(words_list, counts_list, color='#ff9999')
        plt.title('高频词TOP20')
        plt.xlabel('出现次数')
        plt.ylabel('词语')
        plt.gca().invert_yaxis()
        plt.grid(axis='x', linestyle='--', alpha=0.7)
        plt.tight_layout()

        output_path = os.path.join(current_dir, 'static/高频词TOP20条形图.png')
        plt.savefig(output_path, dpi=150, bbox_inches='tight')
        plt.close()
        logger.info(f"高频词TOP20条形图已保存至 {output_path}")
    except Exception as e:
        logger.error(f"生成词频条形图失败: {e}")


def create_movie_table(movie_name: str) -> str:
    """
    创建电影评论表
    
    Args:
        movie_name: 电影名称
    
    Returns:
        表名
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

    if db_manager.execute_update(create_table_query):
        logger.info(f"创建表: {table_name}")
    
    return table_name


def insert_reviews_data(table_name: str, data_list: List[Dict[str, Any]]):
    """
    批量插入评论数据
    
    Args:
        table_name: 表名
        data_list: 数据列表
    """
    if not data_list:
        logger.warning("数据为空，无需插入数据库")
        return

    try:
        columns = ', '.join(data_list[0].keys())
        placeholders = ', '.join(['%s'] * len(data_list[0]))

        insert_query = f"INSERT INTO {table_name} ({columns}) VALUES ({placeholders})"

        values = [tuple(row.values()) for row in data_list]

        with db_manager.get_cursor() as cursor:
            if cursor is None:
                return
            cursor.executemany(insert_query, values)
        
        logger.info(f"成功插入 {len(data_list)} 条数据到 {table_name}")
    except Exception as e:
        logger.error(f"插入数据错误: {e}")
        if data_list:
            logger.error(f"错误数据示例: {data_list[0]}")


def save_to_database(df: pd.DataFrame, movie_name: str):
    """
    保存数据到数据库
    
    Args:
        df: 数据DataFrame
        movie_name: 电影名称
    """
    try:
        table_name = create_movie_table(movie_name)
        data_to_insert = df.to_dict('records')
        insert_reviews_data(table_name, data_to_insert)
    except Exception as e:
        logger.error(f"保存到数据库失败: {e}")


def generate_visualizations(df: pd.DataFrame, all_comments: str):
    """
    生成所有可视化图表
    
    Args:
        df: 数据DataFrame
        all_comments: 所有评论文本
    """
    generate_wordcloud(all_comments, 'static/wordcloud.png')
    plot_sentiment_distribution(df)
    plot_user_rating_distribution(df)
    plot_comment_time_trend(df)
    plot_emotional_score_distribution(df)
    plot_word_frequency_bar(all_comments)


@with_retry(
    retry_policy=RetryPolicy(max_retries=3, initial_delay=2.0),
    exceptions=(Exception,)
)
def fetch_movie_info(page: ChromiumPage) -> Tuple[str, str, str, str, str]:
    """
    获取电影基本信息（带重试机制）
    
    Args:
        page: 页面对象
    
    Returns:
        (电影名称, 年份, 评分, 评价人数, 电影ID)
    """
    movie_name = "未知电影"
    movie_year = "未知年份"
    movie_score = "N/A"
    evaluators_count = "N/A"
    movie_id = None

    try:
        title_elem = DoubanElementLocator.find_element(page, DoubanElementLocator.MOVIE_TITLE_SELECTORS)
        if title_elem:
            movie_name = title_elem.text
            logger.info(f'电影名称: {movie_name}')
    except Exception as e:
        logger.error(f"获取电影名称失败: {e}")

    try:
        year_elem = DoubanElementLocator.find_element(page, DoubanElementLocator.MOVIE_YEAR_SELECTORS)
        if year_elem:
            movie_year = year_elem.text
            logger.info(f'电影年份: {movie_year}')
    except Exception as e:
        logger.error(f"获取电影年份失败: {e}")

    try:
        score_elem = DoubanElementLocator.find_element(page, DoubanElementLocator.MOVIE_SCORE_SELECTORS)
        if score_elem:
            movie_score = score_elem.text
            logger.info(f'豆瓣评分: {movie_score}')
    except Exception as e:
        logger.error(f"获取豆瓣评分失败: {e}")

    try:
        eval_elem = DoubanElementLocator.find_element(page, DoubanElementLocator.EVALUATORS_COUNT_SELECTORS)
        if eval_elem:
            evaluators_count = eval_elem.text
            logger.info(f'评价人数: {evaluators_count}')
    except Exception as e:
        logger.error(f"获取评价人数失败: {e}")

    try:
        link_elem = DoubanElementLocator.find_element(page, DoubanElementLocator.HOT_COMMENTS_LINK_SELECTORS)
        if link_elem:
            url_short_review = link_elem.attr('href')
            parts = url_short_review.split('/')
            subject_index = parts.index('subject') if 'subject' in parts else -1

            if subject_index != -1 and len(parts) > subject_index + 1:
                movie_id = parts[subject_index + 1].split('?')[0].split('/')[0]
                logger.info(f"提取的电影ID: {movie_id}")
    except Exception as e:
        logger.error(f"获取短评链接失败: {e}")

    return movie_name, movie_year, movie_score, evaluators_count, movie_id


def process_comment(
    tag_div,
    stop_words: set,
    movie_name: str,
    movie_year: str,
    movie_score: str,
    evaluators_count: str
) -> Optional[Dict[str, Any]]:
    """
    处理单条评论
    
    Args:
        tag_div: 评论元素
        stop_words: 停用词集合
        movie_name: 电影名称
        movie_year: 电影年份
        movie_score: 电影评分
        evaluators_count: 评价人数
    
    Returns:
        处理后的评论数据字典
    """
    try:
        comment_elem = DoubanElementLocator.find_element(tag_div, DoubanElementLocator.COMMENT_CONTENT_SELECTORS)
        if not comment_elem:
            return None
        
        comment_content = comment_elem.text
        logger.debug(f"评论内容: {comment_content[:30]}...")

        try:
            rating_elem = DoubanElementLocator.find_element(tag_div, DoubanElementLocator.COMMENT_RATING_SELECTORS)
            user_rating = rating_elem.attr('title') if rating_elem else '未评'
        except:
            user_rating = '未评'

        try:
            time_elem = DoubanElementLocator.find_element(tag_div, DoubanElementLocator.COMMENT_TIME_SELECTORS)
            comment_time = time_elem.text if time_elem else datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        except:
            comment_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        cleaned_comments = clean_text(comment_content)
        tokenized_comments = tokenize_and_remove_stopwords(cleaned_comments, stop_words)

        sentiment = analyze_sentiment(tokenized_comments)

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
            'comment_content': tokenized_comments,
            'comment_time': comment_time,
            'sentiment': sentiment,
            'emotional_score': emotional_score
        }
    except Exception as e:
        logger.error(f"处理评论失败: {e}")
        return None


def main(movie_url: str, num_pages: int):
    """
    爬虫主函数
    
    Args:
        movie_url: 电影URL
        num_pages: 爬取页数
    """
    global app_state
    
    logger.info(f"开始爬取: {movie_url} (页数: {num_pages})")

    stop_words = load_stop_words('STOP_WORDS.txt')

    try:
        tab = ChromiumPage()
        tab.get(movie_url)
        
        crawler_delay.wait()
        logger.info("页面加载完成")
    except Exception as e:
        logger.error(f"浏览器初始化失败: {e}")
        app_state.end_crawl()
        return

    try:
        movie_name, movie_year, movie_score, evaluators_count, movie_id = fetch_movie_info(tab)
        
        if movie_name != "未知电影":
            app_state.current_movie_name = f"{movie_name} ({movie_year})"

        comments_list: List[Dict[str, Any]] = []
        all_comments = ''

        if movie_id:
            for i in range(num_pages):
                try:
                    start = i * 20
                    page_url = (
                        f'https://movie.douban.com/subject/{movie_id}/comments?'
                        f'start={start}&limit=20&status=P&sort=new_score'
                    )
                    logger.info(f"爬取页面: {page_url}")

                    tab.get(page_url)
                    crawler_delay.wait()

                    comments = DoubanElementLocator.find_elements(tab, DoubanElementLocator.COMMENT_ITEMS_SELECTORS)
                    logger.info(f"找到 {len(comments)} 条评论")

                    for tag_div in comments:
                        comment_data = process_comment(
                            tag_div, stop_words, movie_name, movie_year, movie_score, evaluators_count
                        )
                        if comment_data:
                            comments_list.append(comment_data)
                            all_comments += comment_data['comment_content'] + ' '
                except Exception as e:
                    logger.error(f"处理第 {i + 1} 页时出错: {e}")
                    continue

        try:
            tab.quit()
            logger.info("浏览器已关闭")
        except:
            pass

        if comments_list:
            df = pd.DataFrame(comments_list)
            csv_path = os.path.join(current_dir, '豆瓣短评.csv')
            df.to_csv(csv_path, index=False, encoding='utf-8-sig')
            logger.info(f'数据保存成功: {csv_path}')

            save_to_database(df, movie_name)
            generate_visualizations(df, all_comments)
        else:
            logger.warning("未抓取到任何评论数据")

        logger.info("爬取完成")
    finally:
        app_state.end_crawl()


def run_crawler(movie_url: str, num_pages: int):
    """
    在独立线程中启动爬虫
    
    Args:
        movie_url: 电影URL
        num_pages: 爬取页数
    """
    thread = threading.Thread(target=lambda: main(movie_url, num_pages))
    thread.start()
    logger.info(f"启动爬虫线程: {movie_url}")


if __name__ == '__main__':
    init_database()

    mytoken = get_baidu_token()

    app.run(debug=True, port=5000, threaded=True)
