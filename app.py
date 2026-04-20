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
    
    # 读取评论数据并筛选精评
    elite_comments_data = []
    try:
        csv_path = os.path.join(current_dir, '豆瓣短评.csv')
        if os.path.exists(csv_path):
            df = pd.read_csv(csv_path)
            if not df.empty:
                # 提取所有评论内容
                all_comments = ' '.join(df['comment_content'].dropna().tolist())
                
                # 提取关键词
                keywords = extract_keywords_from_comments(all_comments)
                
                # 筛选精评
                elite_comments = select_elite_comments(df, keywords, top_n=5)
                
                # 准备精评数据供前端展示
                for idx, row in elite_comments.iterrows():
                    elite_comments_data.append({
                        'comment_content': row['comment_content'],
                        'user_score': row.get('user_score', '未评'),
                        'sentiment': row.get('sentiment', '中性'),
                        'emotional_score': round(float(row.get('emotional_score', 0.5)), 2),
                        'comment_time': row.get('comment_time', ''),
                        'total_score': round(float(row.get('total_score', 0)), 2) if pd.notna(row.get('total_score')) else 0,
                        'relevance_score': round(float(row.get('relevance_score', 0)), 2) if pd.notna(row.get('relevance_score')) else 0,
                        'quality_score': round(float(row.get('quality_score', 0)), 2) if pd.notna(row.get('quality_score')) else 0,
                        'sentiment_strength': round(float(row.get('sentiment_strength', 0)), 2) if pd.notna(row.get('sentiment_strength')) else 0,
                        'duplicate_count': int(row.get('duplicate_count', 1)) if pd.notna(row.get('duplicate_count')) else 1
                    })
    except Exception as e:
        logger.error(f"加载精评数据失败: {e}")
    
    return render_template('results.html', 
                         timestamp=timestamp, 
                         movie_name=current_movie_name,
                         elite_comments=elite_comments_data)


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
      comment_content TEXT NOT NULL,
      comment_time VARCHAR(50) NOT NULL,
      sentiment VARCHAR(10) NOT NULL,
      emotional_score FLOAT NOT NULL
    ) ENGINE = InnoDB;
    """

    execute_query(connection, create_table_query)
    logger.info(f"创建表: {table_name}")
    return table_name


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

        # 存储到数据库
        save_to_database(df, movie_name)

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

    # 插入数据 - 修复部分
    # 将DataFrame转换为字典列表
    data_to_insert = df.to_dict('records')
    insert_data(connection, table_name, data_to_insert)

    # 关闭连接
    connection.close()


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


def extract_keywords_from_comments(all_comments, top_n=30):
    """从所有评论中提取关键词和权重"""
    try:
        words = jieba.lcut(all_comments)
        word_counts = Counter(words)
        
        # 过滤停用词和单个字符
        stop_words = load_stop_words('STOP_WORDS.txt')
        filtered_counts = {word: count for word, count in word_counts.items()
                           if len(word) > 1 and not word.isdigit() and word not in stop_words}
        
        if not filtered_counts:
            return {}
        
        # 按词频排序
        sorted_words = sorted(filtered_counts.items(), key=lambda x: x[1], reverse=True)
        
        # 计算最大词频用于归一化
        max_count = sorted_words[0][1] if sorted_words else 1
        
        # 返回前N个关键词及其权重（归一化到0-1）
        keywords = {}
        for word, count in sorted_words[:top_n]:
            keywords[word] = count / max_count
        
        return keywords
    except Exception as e:
        logger.error(f"提取关键词失败: {e}")
        return {}


def calculate_comment_relevance(comment, keywords):
    """计算评论与关键词的相关性评分"""
    try:
        if not comment or not keywords:
            return 0
        
        comment_words = set(jieba.lcut(comment))
        relevance_score = 0
        
        for keyword, weight in keywords.items():
            if keyword in comment_words:
                relevance_score += weight
        
        return relevance_score
    except Exception as e:
        logger.error(f"计算评论相关性失败: {e}")
        return 0


def calculate_comment_quality(comment):
    """计算评论质量评分（基于长度和内容丰富度）"""
    try:
        if not comment:
            return 0
        
        words = jieba.lcut(comment)
        word_count = len([w for w in words if len(w.strip()) > 0])
        
        # 长度评分：10-50个词为最佳，太短或太长都会扣分
        if word_count < 5:
            length_score = 0.2
        elif word_count < 10:
            length_score = 0.5
        elif word_count < 20:
            length_score = 0.8
        elif word_count < 50:
            length_score = 1.0
        elif word_count < 100:
            length_score = 0.9
        else:
            length_score = 0.7
        
        # 词汇多样性评分
        unique_words = set(words)
        diversity_score = len(unique_words) / max(word_count, 1)
        
        # 综合质量评分
        quality_score = length_score * 0.6 + diversity_score * 0.4
        
        return quality_score
    except Exception as e:
        logger.error(f"计算评论质量失败: {e}")
        return 0


def calculate_sentiment_strength(emotional_score):
    """计算情感强度评分（极端情感更有代表性）"""
    try:
        # 情感越极端（接近0或1），强度越高
        if emotional_score >= 0.5:
            strength = (emotional_score - 0.5) * 2
        else:
            strength = (0.5 - emotional_score) * 2
        
        return strength
    except Exception as e:
        logger.error(f"计算情感强度失败: {e}")
        return 0.5


def calculate_global_word_frequency(comments_df):
    """
    计算全局词汇频率（O(n)时间复杂度）
    返回：{词汇: 出现次数, ...}
    """
    try:
        if comments_df.empty:
            return {}
        
        global_word_counts = Counter()
        comments = comments_df['comment_content'].tolist()
        
        for comment in comments:
            if pd.isna(comment) or not comment:
                continue
            words = jieba.lcut(str(comment))
            # 过滤单个字符和停用词
            stop_words = load_stop_words('STOP_WORDS.txt')
            filtered_words = [w for w in words if len(w.strip()) > 1 and w not in stop_words]
            global_word_counts.update(filtered_words)
        
        return global_word_counts
    except Exception as e:
        logger.error(f"计算全局词汇频率失败: {e}")
        return {}


def get_high_frequency_words(word_counts, top_n=50, min_freq=2):
    """
    从词汇频率中提取高频词汇
    返回：{词汇: 频率权重, ...} 权重归一化到0-1
    """
    try:
        if not word_counts:
            return {}
        
        # 过滤低频词
        filtered = {word: count for word, count in word_counts.items() if count >= min_freq}
        
        if not filtered:
            return {}
        
        # 按频率排序
        sorted_words = sorted(filtered.items(), key=lambda x: x[1], reverse=True)[:top_n]
        
        # 归一化权重
        max_count = sorted_words[0][1] if sorted_words else 1
        high_freq_words = {word: count / max_count for word, count in sorted_words}
        
        logger.info(f"提取到 {len(high_freq_words)} 个高频词汇，最高频词出现 {max_count} 次")
        
        return high_freq_words
    except Exception as e:
        logger.error(f"提取高频词汇失败: {e}")
        return {}


def group_comments_by_feature_words(comments_df, high_freq_words, movie_keywords, top_k_features=10):
    """
    基于特征词汇对评论进行分组（O(n)时间复杂度）
    
    算法说明：
    1. 为每条评论提取"特征签名"：包含的Top-K个重要词汇（高频词+电影关键词）
    2. 使用签名作为哈希键进行分组
    3. 相同签名的评论被认为是相似的/讨论相同话题的
    
    返回：{组签名: {
        'indices': [评论索引列表],
        'high_freq_words': [组内高频词],
        'movie_keywords': [组内电影关键词],
        'group_size': 组大小
    }, ...}
    """
    try:
        if comments_df.empty:
            return {}
        
        groups = {}
        comments = comments_df['comment_content'].tolist()
        
        # 合并高频词和电影关键词作为特征词汇
        feature_words = set(high_freq_words.keys()) | set(movie_keywords.keys())
        
        for idx, comment in enumerate(comments):
            if pd.isna(comment) or not comment:
                continue
            
            # 提取评论中的词汇
            words = set(jieba.lcut(str(comment)))
            
            # 找到评论中包含的特征词汇
            comment_features = words & feature_words
            
            if not comment_features:
                # 没有特征词汇的评论单独处理
                group_key = '__no_features__'
            else:
                # 按重要性排序（电影关键词 > 高频词），取Top-K
                def get_word_importance(word):
                    if word in movie_keywords:
                        return (2, movie_keywords[word])  # 电影关键词优先级更高
                    elif word in high_freq_words:
                        return (1, high_freq_words[word])
                    return (0, 0)
                
                # 按重要性排序
                sorted_features = sorted(comment_features, key=get_word_importance, reverse=True)[:top_k_features]
                
                # 创建稳定的组签名（排序后拼接）
                group_key = '|'.join(sorted(sorted_features))
            
            # 添加到对应组
            if group_key not in groups:
                groups[group_key] = {
                    'indices': [],
                    'high_freq_words': set(),
                    'movie_keywords': set(),
                    'group_key': group_key
                }
            
            groups[group_key]['indices'].append(idx)
            
            # 记录该评论包含的词汇
            for word in comment_features:
                if word in high_freq_words:
                    groups[group_key]['high_freq_words'].add(word)
                if word in movie_keywords:
                    groups[group_key]['movie_keywords'].add(word)
        
        # 转换为列表并计算组大小
        result_groups = {}
        for group_key, group_data in groups.items():
            result_groups[group_key] = {
                'indices': group_data['indices'],
                'high_freq_words': list(group_data['high_freq_words']),
                'movie_keywords': list(group_data['movie_keywords']),
                'group_size': len(group_data['indices']),
                'group_key': group_key
            }
        
        logger.info(f"基于特征词汇将评论分为 {len(result_groups)} 个话题组")
        
        return result_groups
    except Exception as e:
        logger.error(f"评论分组失败: {e}")
        return {}


def calculate_group_importance(group_data, high_freq_words, movie_keywords):
    """
    计算评论组的重要性评分
    考虑因素：
    1. 组大小（评论数量）- 重复量越高越重要
    2. 包含的电影关键词数量和权重
    3. 包含的高频词汇数量和权重
    """
    try:
        group_size = group_data['group_size']
        group_movie_keywords = group_data['movie_keywords']
        group_high_freq_words = group_data['high_freq_words']
        
        # 1. 组大小评分（归一化）
        size_score = min(group_size / 10.0, 1.0)  # 10条评论以上满分
        
        # 2. 电影关键词评分
        keyword_score = 0.0
        for word in group_movie_keywords:
            if word in movie_keywords:
                keyword_score += movie_keywords[word]
        keyword_score = min(keyword_score, 1.0)
        
        # 3. 高频词汇评分
        freq_score = 0.0
        for word in group_high_freq_words:
            if word in high_freq_words:
                freq_score += high_freq_words[word]
        freq_score = min(freq_score, 1.0)
        
        # 综合评分（加权）
        total_score = (
            size_score * 0.40 +      # 组大小权重最高（重复量）
            keyword_score * 0.35 +   # 电影关键词
            freq_score * 0.25        # 高频词汇
        )
        
        return {
            'total_score': total_score,
            'size_score': size_score,
            'keyword_score': keyword_score,
            'freq_score': freq_score,
            'group_size': group_size
        }
    except Exception as e:
        logger.error(f"计算组重要性失败: {e}")
        return {'total_score': 0, 'size_score': 0, 'keyword_score': 0, 'freq_score': 0, 'group_size': 1}


def select_best_comment_from_group(group_indices, comments_df, movie_keywords, high_freq_words):
    """
    从评论组中选择最佳评论作为代表
    选择标准：
    1. 包含最多的电影关键词和高频词汇
    2. 评论质量最高
    3. 情感强度最强
    """
    try:
        if not group_indices:
            return None
        
        best_idx = None
        best_score = -1
        
        for idx in group_indices:
            if idx >= len(comments_df):
                continue
            
            row = comments_df.iloc[idx]
            comment = row['comment_content']
            emotional_score = row['emotional_score']
            
            # 1. 词汇相关性评分
            words = set(jieba.lcut(str(comment)))
            
            keyword_match = 0
            for word in words:
                if word in movie_keywords:
                    keyword_match += movie_keywords[word]
            
            freq_match = 0
            for word in words:
                if word in high_freq_words:
                    freq_match += high_freq_words[word]
            
            # 2. 评论质量
            quality_score = calculate_comment_quality(comment)
            
            # 3. 情感强度
            sentiment_strength = calculate_sentiment_strength(emotional_score)
            
            # 综合评分
            total_score = (
                keyword_match * 0.35 +
                freq_match * 0.25 +
                quality_score * 0.25 +
                sentiment_strength * 0.15
            )
            
            if total_score > best_score:
                best_score = total_score
                best_idx = idx
        
        return best_idx
    except Exception as e:
        logger.error(f"选择组内最佳评论失败: {e}")
        return group_indices[0] if group_indices else None


def select_elite_comments_optimized(comments_df, movie_keywords, top_n=5):
    """
    优化的精评筛选算法（O(n)时间复杂度）
    
    算法流程：
    1. 统计全局词汇频率，找出高频词汇
    2. 基于特征词汇（高频词+电影关键词）对评论进行分组
    3. 计算每个组的重要性评分
    4. 从重要性最高的组中选择最佳评论作为精评
    
    优势：
    - 时间复杂度：O(n)，远优于原算法的O(n²)
    - 优先选择：包含高频词汇（重复量高）+ 电影关键词的评论组
    - 每个组选择最佳评论，确保精评质量
    """
    try:
        if comments_df.empty:
            return pd.DataFrame()
        
        logger.info("=== 开始优化的精评筛选 ===")
        
        # 步骤1：统计全局词汇频率
        logger.info("步骤1: 统计全局词汇频率...")
        global_word_counts = calculate_global_word_frequency(comments_df)
        
        # 步骤2：提取高频词汇
        logger.info("步骤2: 提取高频词汇...")
        high_freq_words = get_high_frequency_words(global_word_counts, top_n=50, min_freq=2)
        
        if high_freq_words:
            logger.info(f"高频词汇TOP10: {list(high_freq_words.keys())[:10]}")
        
        # 步骤3：基于特征词汇分组评论
        logger.info("步骤3: 基于特征词汇分组评论...")
        comment_groups = group_comments_by_feature_words(
            comments_df, high_freq_words, movie_keywords, top_k_features=10
        )
        
        if not comment_groups:
            logger.warning("未能创建任何评论组，使用备用策略...")
            # 备用策略：简单排序选择
            return select_elite_comments_fallback(comments_df, movie_keywords, top_n)
        
        # 步骤4：计算每个组的重要性并排序
        logger.info("步骤4: 计算组重要性并排序...")
        group_scores = []
        for group_key, group_data in comment_groups.items():
            importance = calculate_group_importance(group_data, high_freq_words, movie_keywords)
            group_scores.append({
                'group_key': group_key,
                'group_data': group_data,
                'importance': importance
            })
        
        # 按重要性排序
        group_scores.sort(key=lambda x: x['importance']['total_score'], reverse=True)
        
        logger.info(f"最重要的5个话题组:")
        for i, gs in enumerate(group_scores[:5]):
            imp = gs['importance']
            logger.info(f"  组{i+1}: 大小={imp['group_size']}, 关键词={gs['group_data']['movie_keywords'][:5]}, 评分={imp['total_score']:.2f}")
        
        # 步骤5：从每个重要组中选择最佳评论
        logger.info("步骤5: 从各组选择最佳评论...")
        selected_indices = []
        selected_groups = set()
        
        for gs in group_scores:
            if len(selected_indices) >= top_n:
                break
            
            group_key = gs['group_key']
            
            # 跳过无特征组（除非是唯一选择）
            if group_key == '__no_features__' and len(selected_indices) > 0:
                continue
            
            # 从该组选择最佳评论
            best_idx = select_best_comment_from_group(
                gs['group_data']['indices'],
                comments_df,
                movie_keywords,
                high_freq_words
            )
            
            if best_idx is not None and best_idx not in selected_indices:
                selected_indices.append(best_idx)
                selected_groups.add(group_key)
        
        # 如果选择不足，补充其他评论
        if len(selected_indices) < top_n:
            logger.info(f"补充选择剩余 {top_n - len(selected_indices)} 条评论...")
            for idx in range(len(comments_df)):
                if len(selected_indices) >= top_n:
                    break
                if idx not in selected_indices:
                    selected_indices.append(idx)
        
        # 步骤6：准备精评数据
        logger.info("步骤6: 准备精评数据...")
        elite_comments = comments_df.iloc[selected_indices].copy()
        
        # 为每条精评添加评分信息
        elite_comments['total_score'] = 0.0
        elite_comments['relevance_score'] = 0.0
        elite_comments['quality_score'] = 0.0
        elite_comments['sentiment_strength'] = 0.0
        elite_comments['group_size'] = 1
        elite_comments['group_keywords'] = ''
        
        # 创建一个字典来存储每个索引对应的评分信息
        index_score_map = {}
        for gs in group_scores:
            for idx in gs['group_data']['indices']:
                if idx in selected_indices:
                    index_score_map[idx] = {
                        'importance': gs['importance'],
                        'group_data': gs['group_data']
                    }
        
        for i, idx in enumerate(selected_indices):
            if idx in index_score_map:
                score_info = index_score_map[idx]
                importance = score_info['importance']
                group_data = score_info['group_data']
                
                # 计算详细评分
                row = comments_df.iloc[idx]
                comment = row['comment_content']
                emotional_score = row['emotional_score']
                
                relevance_score = calculate_comment_relevance(comment, movie_keywords)
                quality_score = calculate_comment_quality(comment)
                sentiment_strength = calculate_sentiment_strength(emotional_score)
                
                # 使用组重要性作为总评分的基础
                total_score = importance['total_score'] * 0.5 + relevance_score * 0.5
                
                # 赋值 - 使用loc而不是at，因为iloc选择后索引可能变化
                # 找到elite_comments中对应行的位置
                mask = elite_comments.index == idx
                if mask.any():
                    elite_comments.loc[mask, 'total_score'] = round(total_score, 2)
                    elite_comments.loc[mask, 'relevance_score'] = round(relevance_score, 2)
                    elite_comments.loc[mask, 'quality_score'] = round(quality_score, 2)
                    elite_comments.loc[mask, 'sentiment_strength'] = round(sentiment_strength, 2)
                    elite_comments.loc[mask, 'group_size'] = importance['group_size']
                    elite_comments.loc[mask, 'group_keywords'] = ', '.join(group_data['movie_keywords'][:5])
        
        # 按总评分排序
        elite_comments = elite_comments.sort_values(by='total_score', ascending=False)
        
        logger.info(f"=== 精评筛选完成，共 {len(elite_comments)} 条精评 ===")
        
        return elite_comments
    except Exception as e:
        logger.error(f"优化精评筛选失败: {e}")
        import traceback
        traceback.print_exc()
        return select_elite_comments_fallback(comments_df, movie_keywords, top_n)


def select_elite_comments_fallback(comments_df, keywords, top_n=5):
    """
    备用的精评筛选策略（当优化算法失败时使用）
    简单但可靠的实现
    """
    try:
        if comments_df.empty:
            return pd.DataFrame()
        
        scores = []
        
        for idx, row in comments_df.iterrows():
            comment = row['comment_content']
            emotional_score = row['emotional_score']
            
            relevance_score = calculate_comment_relevance(comment, keywords)
            quality_score = calculate_comment_quality(comment)
            sentiment_strength = calculate_sentiment_strength(emotional_score)
            
            total_score = relevance_score * 0.4 + quality_score * 0.3 + sentiment_strength * 0.3
            
            scores.append({
                'index': idx,
                'total_score': total_score,
                'relevance_score': relevance_score,
                'quality_score': quality_score,
                'sentiment_strength': sentiment_strength
            })
        
        # 排序并选择Top N
        scores.sort(key=lambda x: x['total_score'], reverse=True)
        selected = scores[:top_n]
        
        # 准备结果
        indices = [s['index'] for s in selected]
        elite_comments = comments_df.iloc[indices].copy()
        
        # 添加评分列
        elite_comments['total_score'] = 0.0
        elite_comments['relevance_score'] = 0.0
        elite_comments['quality_score'] = 0.0
        elite_comments['sentiment_strength'] = 0.0
        elite_comments['group_size'] = 1
        elite_comments['group_keywords'] = ''
        
        # 创建评分映射字典
        score_map = {s['index']: s for s in selected}
        
        for idx in elite_comments.index:
            if idx in score_map:
                s = score_map[idx]
                mask = elite_comments.index == idx
                if mask.any():
                    elite_comments.loc[mask, 'total_score'] = round(s['total_score'], 2)
                    elite_comments.loc[mask, 'relevance_score'] = round(s['relevance_score'], 2)
                    elite_comments.loc[mask, 'quality_score'] = round(s['quality_score'], 2)
                    elite_comments.loc[mask, 'sentiment_strength'] = round(s['sentiment_strength'], 2)
        
        return elite_comments
    except Exception as e:
        logger.error(f"备用精评筛选失败: {e}")
        return pd.DataFrame()


def select_elite_comments(comments_df, keywords, top_n=5):
    """
    统一的精评筛选入口
    使用优化的O(n)算法
    """
    return select_elite_comments_optimized(comments_df, keywords, top_n)


if __name__ == '__main__':
    # 初始化数据库
    init_database()

    # 获取百度API token
    mytoken = get_baidu_token()

    # 启动应用
    app.run(debug=True, port=5000, threaded=True)