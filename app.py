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
import uuid
import secrets

app = Flask(__name__)

def generate_secure_key():
    return secrets.token_hex(32)

app.secret_key = generate_secure_key()

crawl_data = {}
crawl_lock = threading.Lock()

DB_CONFIG = {
    'host': 'localhost',
    'user': 'root',
    'password': '123456',
    'database': 'movie_crawler_db'
}

REVIEWS_DB_CONFIG = {
    'host': 'localhost',
    'user': 'root',
    'password': '123456',
    'database': 'douban_reviews'
}

def setup_logging():
    log_dir = os.path.join(os.getcwd(), 'logs')
    if not os.path.exists(log_dir):
        os.makedirs(log_dir)

    log_file = os.path.join(log_dir, 'app.log')

    logger = logging.getLogger()
    logger.setLevel(logging.INFO)

    file_handler = RotatingFileHandler(
        log_file, maxBytes=1024 * 1024 * 5, backupCount=5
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

def get_db_connection():
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        return conn
    except Error as e:
        logger.error(f"数据库连接错误: {e}")
        return None

def get_reviews_db_connection():
    try:
        conn = mysql.connector.connect(**REVIEWS_DB_CONFIG)
        return conn
    except Error as e:
        logger.error(f"评论数据库连接错误: {e}")
        return None

def init_database():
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
        ) ENGINE=InnoDB
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS crawl_history (
            id INT AUTO_INCREMENT PRIMARY KEY,
            user_id INT NOT NULL,
            movie_url VARCHAR(255) NOT NULL,
            movie_name VARCHAR(255),
            num_pages INT NOT NULL,
            crawl_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            crawl_id VARCHAR(36),
            FOREIGN KEY (user_id) REFERENCES users(id)
        ) ENGINE=InnoDB
        """)

        conn.commit()
        logger.info("数据库表初始化成功")
    except Error as e:
        logger.error(f"数据库初始化错误: {e}")
    finally:
        try:
            if conn.is_connected():
                cursor.close()
                conn.close()
        except:
            pass

def init_reviews_database():
    try:
        conn = mysql.connector.connect(
            host=REVIEWS_DB_CONFIG['host'],
            user=REVIEWS_DB_CONFIG['user'],
            password=REVIEWS_DB_CONFIG['password']
        )
        cursor = conn.cursor()
        cursor.execute(f"CREATE DATABASE IF NOT EXISTS {REVIEWS_DB_CONFIG['database']} CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
        conn.commit()
        cursor.close()
        conn.close()
        logger.info("评论数据库初始化成功")
    except Error as e:
        logger.error(f"评论数据库初始化错误: {e}")

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip()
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

        if not re.match(r'^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$', email):
            flash('请输入有效的邮箱地址', 'danger')
            return render_template('register.html')

        conn = None
        try:
            conn = get_db_connection()
            if conn is None:
                flash('数据库连接失败', 'danger')
                return render_template('register.html')

            cursor = conn.cursor()
            cursor.execute("SELECT id FROM users WHERE username = %s", (username,))
            existing_user = cursor.fetchone()

            if existing_user:
                flash('用户名已存在，请选择其他用户名', 'danger')
                return render_template('register.html')

            cursor.execute("SELECT id FROM users WHERE email = %s", (email,))
            existing_email = cursor.fetchone()

            if existing_email:
                flash('邮箱已被注册，请使用其他邮箱', 'danger')
                return render_template('register.html')

            password_hash = generate_password_hash(password)
            cursor.execute(
                "INSERT INTO users (username, email, password_hash) VALUES (%s, %s, %s)",
                (username, email, password_hash)
            )
            conn.commit()

            flash('注册成功！请登录', 'success')
            return redirect(url_for('login'))
        except Error as e:
            logger.error(f"注册错误: {e}")
            flash('注册失败，请稍后重试', 'danger')
            return render_template('register.html')
        finally:
            try:
                if conn and conn.is_connected():
                    cursor.close()
                    conn.close()
            except:
                pass

    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')

        conn = None
        try:
            conn = get_db_connection()
            if conn is None:
                flash('数据库连接失败', 'danger')
                return render_template('login.html')

            cursor = conn.cursor(dictionary=True)
            cursor.execute("SELECT * FROM users WHERE username = %s", (username,))
            user = cursor.fetchone()

            if user and check_password_hash(user['password_hash'], password):
                session['user_id'] = user['id']
                session['username'] = user['username']

                update_cursor = conn.cursor()
                update_cursor.execute("UPDATE users SET last_login = CURRENT_TIMESTAMP WHERE id = %s", (user['id'],))
                conn.commit()

                flash('登录成功！', 'success')
                return redirect(url_for('index'))
            else:
                flash('用户名或密码错误', 'danger')
        except Error as e:
            logger.error(f"登录错误: {e}")
            flash('登录失败，请稍后重试', 'danger')
        finally:
            try:
                if conn and conn.is_connected():
                    cursor.close()
                    conn.close()
            except:
                pass

    return render_template('login.html')

@app.route('/logout')
def logout():
    session.pop('user_id', None)
    session.pop('username', None)
    flash('您已成功注销', 'success')
    return redirect(url_for('login'))

def login_required(f):
    @functools.wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('请先登录', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def generate_crawl_id():
    return str(uuid.uuid4())

def get_crawl_data(crawl_id):
    with crawl_lock:
        return crawl_data.get(crawl_id, {})

def set_crawl_data(crawl_id, key, value):
    with crawl_lock:
        if crawl_id not in crawl_data:
            crawl_data[crawl_id] = {}
        crawl_data[crawl_id][key] = value

@app.route('/', methods=['GET', 'POST'])
@login_required
def index():
    if request.method == 'POST':
        movie_url = request.form.get('movie_url', '').strip()
        num_pages_str = request.form.get('num_pages', '').strip()

        if not movie_url:
            return render_template('index.html', error="请输入电影网址")

        douban_pattern = r'^https?://movie\.douban\.com/subject/\d+/?.*$'
        if not re.match(douban_pattern, movie_url):
            return render_template('index.html', error="请输入有效的豆瓣电影网址")

        try:
            num_pages = int(num_pages_str)
            if num_pages <= 0:
                raise ValueError("页数必须是正整数")
            if num_pages > 50:
                num_pages = 50
        except ValueError:
            return render_template('index.html', error="请输入有效的页数")

        crawl_id = generate_crawl_id()
        set_crawl_data(crawl_id, 'movie_name', '')
        set_crawl_data(crawl_id, 'status', 'running')

        session['crawl_id'] = crawl_id

        conn = None
        try:
            conn = get_db_connection()
            if conn:
                cursor = conn.cursor()
                cursor.execute(
                    "INSERT INTO crawl_history (user_id, movie_url, movie_name, num_pages, crawl_id) VALUES (%s, %s, %s, %s, %s)",
                    (session['user_id'], movie_url, "爬取中...", num_pages, crawl_id)
                )
                conn.commit()
        except Error as e:
            logger.error(f"保存爬取历史错误: {e}")
        finally:
            try:
                if conn and conn.is_connected():
                    cursor.close()
                    conn.close()
            except:
                pass

        run_crawler(movie_url, num_pages, crawl_id)
        return redirect(url_for('results'))

    return render_template('index.html', username=session.get('username', ''))

@app.route('/results')
@login_required
def results():
    crawl_id = session.get('crawl_id', '')
    crawl_info = get_crawl_data(crawl_id)
    movie_name = crawl_info.get('movie_name', '')
    timestamp = int(time.time())
    return render_template('results.html', timestamp=timestamp, movie_name=movie_name)

def load_stop_words(stop_words_file):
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
    try:
        words = jieba.lcut(text)
        filtered_words = [word for word in words if word not in stop_words and len(word) > 1]
        return ' '.join(filtered_words)
    except Exception as e:
        logger.error(f"分词错误: {e}")
        return text

def clean_text(text):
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

def generate_wordcloud(text, output_filename='static/wordcloud.png'):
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
    try:
        s = SnowNLP(comment)
        sentiment_score = s.sentiments
        return '正面' if sentiment_score >= 0.5 else '负面'
    except Exception as e:
        logger.error(f"情感分析失败: {e}")
        return '中性'

def plot_sentiment_distribution_bar(df):
    try:
        if df.empty or 'sentiment' not in df.columns:
            logger.warning("数据为空或缺少情感列，无法生成情感倾向分布柱状图。")
            return

        sentiment_counts = df['sentiment'].value_counts()
        categories = sentiment_counts.index.tolist()
        counts = sentiment_counts.values.tolist()

        colors = ['#66b3ff', '#ff9999', '#99ff99']

        plt.figure(figsize=(10, 6))
        bars = plt.bar(categories, counts, color=colors, edgecolor='black', alpha=0.7)
        plt.xlabel('情感倾向')
        plt.ylabel('评论数量')
        plt.title('情感倾向分布')
        plt.grid(axis='y', linestyle='--', alpha=0.7)

        for bar in bars:
            height = bar.get_height()
            plt.text(bar.get_x() + bar.get_width()/2., height,
                     f'{int(height)}',
                     ha='center', va='bottom', fontsize=11)

        plt.tight_layout()

        output_path = os.path.join(current_dir, 'static/情感倾向分布柱状图.png')
        plt.savefig(output_path, dpi=150)
        plt.close()
        logger.info(f"情感倾向分布柱状图已保存至 {output_path}")
    except Exception as e:
        logger.error(f"生成情感分布柱状图失败: {e}")

def plot_rating_distribution_pie(df):
    try:
        if df.empty or 'user_score' not in df.columns:
            logger.warning("数据为空或缺少评分列，无法生成评分分布饼图。")
            return

        rating_map = {
            '力荐': 5,
            '推荐': 4,
            '还行': 3,
            '较差': 2,
            '很差': 1
        }

        df['rating_value'] = df['user_score'].map(rating_map).fillna(0)
        rating_counts = df['rating_value'].value_counts()

        rating_counts = rating_counts[rating_counts.index > 0]

        if rating_counts.empty:
            logger.warning("没有有效的评分数据")
            return

        labels = [f"{int(i)}星" for i in rating_counts.index]
        sizes = rating_counts.values.tolist()
        colors = ['#ff9999', '#66b3ff', '#99ff99', '#ffcc99', '#c2c2f0']

        plt.figure(figsize=(8, 8))
        plt.pie(sizes, labels=labels, colors=colors, autopct='%1.1f%%', startangle=140)
        plt.title('用户评分分布')
        plt.axis('equal')

        output_path = os.path.join(current_dir, 'static/用户评分分布饼图.png')
        plt.savefig(output_path, dpi=150)
        plt.close()
        logger.info(f"用户评分分布饼图已保存至 {output_path}")
    except Exception as e:
        logger.error(f"生成评分分布饼图失败: {e}")

def plot_comment_time_trend(df):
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

def plot_word_frequency_bar(text):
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

        words, counts = zip(*top_words)

        plt.figure(figsize=(12, 8))
        plt.barh(words, counts, color='#ff9999')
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

def create_reviews_table(connection, table_name):
    cursor = connection.cursor()
    try:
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
        ) ENGINE=InnoDB
        """
        cursor.execute(create_table_query)
        connection.commit()
        logger.info(f"创建表: {table_name}")
    except Error as e:
        logger.error(f"创建表错误: {e}")
    finally:
        cursor.close()

def clear_table_data(connection, table_name):
    cursor = connection.cursor()
    try:
        cursor.execute(f"TRUNCATE TABLE {table_name}")
        connection.commit()
        logger.info(f"已清空表 {table_name} 的数据")
    except Error as e:
        logger.error(f"清空表数据错误: {e}")
    finally:
        cursor.close()

def insert_reviews_data(connection, table_name, data):
    if not data:
        logger.warning("数据为空，无需插入数据库")
        return

    cursor = connection.cursor()
    try:
        columns = ', '.join(data[0].keys())
        placeholders = ', '.join(['%s'] * len(data[0]))
        insert_query = f"INSERT INTO {table_name} ({columns}) VALUES ({placeholders})"

        values = [tuple(row.values()) for row in data]

        cursor.executemany(insert_query, values)
        connection.commit()
        logger.info(f"成功插入 {len(data)} 条数据到 {table_name}")
    except Error as e:
        logger.error(f"插入数据错误: {e}")
        if data:
            logger.error(f"错误数据示例: {data[0]}")
    finally:
        cursor.close()

def get_safe_table_name(movie_name):
    safe_name = re.sub(r'[^\w\s]', '', movie_name).replace(' ', '_')[:50]
    return f"reviews_{safe_name}"

def main(movie_url, num_pages, crawl_id):
    logger.info(f"开始爬取: {movie_url} (页数: {num_pages})")

    stop_words = load_stop_words('STOP_WORDS.txt')

    tab = None
    try:
        tab = ChromiumPage()
        tab.get(movie_url)
        tab.wait(2)
        logger.info("页面加载完成")
    except Exception as e:
        logger.error(f"浏览器初始化失败: {e}")
        return

    movie_name = "未知电影"
    movie_year = "未知年份"

    try:
        movie_name = tab.ele('x://*[@id="content"]/h1/span[1]').text
        movie_year = tab.ele('x://*[@id="content"]/h1/span[2]').text
        logger.info(f'电影名称: {movie_name} ({movie_year})')
        set_crawl_data(crawl_id, 'movie_name', f"{movie_name} ({movie_year})")
    except Exception as e:
        logger.error(f"获取电影信息失败: {e}")
        set_crawl_data(crawl_id, 'movie_name', "未知电影")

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

    movie_id = None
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

    try:
        if tab:
            tab.quit()
            logger.info("浏览器已关闭")
    except Exception as e:
        logger.error(f"关闭浏览器错误: {e}")

    if comments_list:
        df = pd.DataFrame(comments_list)
        csv_path = os.path.join(current_dir, '豆瓣短评.csv')
        df.to_csv(csv_path, index=False, encoding='utf-8-sig')
        logger.info(f'数据保存成功: {csv_path}')

        save_to_database(df, movie_name)

        generate_visualizations(df, all_comments)
    else:
        logger.warning("未抓取到任何评论数据")

    set_crawl_data(crawl_id, 'status', 'completed')
    logger.info("爬取完成")

def process_comment(tag_div, stop_words, movie_name, movie_year, movie_score, evaluators_count):
    try:
        comment_content = tag_div.ele('@class=comment-content').text
        logger.debug(f"评论内容: {comment_content[:30]}...")

        try:
            user_rating = tag_div.ele('@class^=allstar', timeout=1).attr('title')
        except Exception:
            user_rating = '未评'

        try:
            comment_time = tag_div.ele('@class=comment-time', timeout=1).text
        except Exception:
            comment_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        cleaned_comments = clean_text(comment_content)
        tokenized_comments = tokenize_and_remove_stopwords(cleaned_comments, stop_words)

        sentiment = analyze_sentiment(tokenized_comments)

        try:
            s = SnowNLP(tokenized_comments)
            emotional_score = s.sentiments
        except Exception:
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

def save_to_database(df, movie_name):
    init_reviews_database()

    conn = None
    try:
        conn = get_reviews_db_connection()
        if not conn:
            return

        table_name = get_safe_table_name(movie_name)

        create_reviews_table(conn, table_name)

        clear_table_data(conn, table_name)

        data_to_insert = df.to_dict('records')
        insert_reviews_data(conn, table_name, data_to_insert)

    except Exception as e:
        logger.error(f"保存到数据库错误: {e}")
    finally:
        try:
            if conn and conn.is_connected():
                conn.close()
        except:
            pass

def generate_visualizations(df, all_comments):
    generate_wordcloud(all_comments, 'static/wordcloud.png')

    plot_sentiment_distribution_bar(df)

    plot_rating_distribution_pie(df)

    plot_word_frequency_bar(all_comments)

def run_crawler(movie_url, num_pages, crawl_id):
    thread = threading.Thread(target=lambda: main(movie_url, num_pages, crawl_id))
    thread.start()
    logger.info(f"启动爬虫线程: {movie_url}")

@app.route('/static/<path:filename>')
def static_files(filename):
    return send_from_directory('static', filename)

def get_baidu_token():
    url_token = "https://aip.baidubce.com/oauth/2.0/token?grant_type=client_credentials&client_id=ZllqfGQrCtufKKEVwKZl7qhV&client_secret=gLUrIcrSSt2Et8bJx9nyVqZL1YV4tjGX"
    headers = {'Content-Type': 'application/json', 'Accept': 'application/json'}

    try:
        response = requests.post(url_token, headers=headers, timeout=10)
        response.raise_for_status()
        token_data = response.json()
        return token_data.get('access_token', '')
    except requests.exceptions.RequestException as e:
        logger.error(f"获取百度API token失败: {e}")
        return ''

def text_mark(text, mytoken):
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
    except requests.exceptions.RequestException as e:
        logger.error(f"情感分析API请求失败: {e}")
        return 0.5

if __name__ == '__main__':
    init_database()

    mytoken = get_baidu_token()

    app.run(debug=False, port=5000, threaded=True)
