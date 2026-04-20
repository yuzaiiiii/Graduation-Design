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


def detect_duplicate_comments(comments_df, similarity_threshold=0.7):
    """检测重复或相似的评论"""
    try:
        if comments_df.empty:
            return comments_df
        
        # 为每条评论创建一个简化的特征向量（基于关键词）
        comments = comments_df['comment_content'].tolist()
        comment_indices = list(range(len(comments)))
        duplicate_groups = []
        
        # 简单的基于Jaccard相似度的重复检测
        for i in range(len(comments)):
            if i in [idx for group in duplicate_groups for idx in group]:
                continue
            
            current_words = set(jieba.lcut(comments[i]))
            if len(current_words) < 3:
                continue
            
            similar_indices = [i]
            
            for j in range(i + 1, len(comments)):
                if j in [idx for group in duplicate_groups for idx in group]:
                    continue
                
                other_words = set(jieba.lcut(comments[j]))
                if len(other_words) < 3:
                    continue
                
                # 计算Jaccard相似度
                intersection = len(current_words & other_words)
                union = len(current_words | other_words)
                
                if union > 0:
                    similarity = intersection / union
                    if similarity >= similarity_threshold:
                        similar_indices.append(j)
            
            if len(similar_indices) > 1:
                duplicate_groups.append(similar_indices)
        
        # 为重复评论组标记，并选择每组中质量最高的作为代表
        comments_df['is_duplicate'] = False
        comments_df['duplicate_count'] = 1
        
        for group in duplicate_groups:
            if len(group) > 1:
                for idx in group:
                    if idx < len(comments_df):
                        comments_df.iloc[idx, comments_df.columns.get_loc('is_duplicate')] = True
                        comments_df.iloc[idx, comments_df.columns.get_loc('duplicate_count')] = len(group)
        
        return comments_df
    except Exception as e:
        logger.error(f"检测重复评论失败: {e}")
        return comments_df


def select_elite_comments(comments_df, keywords, top_n=5):
    """
    筛选精评：综合考虑以下因素
    1. 与电影关键词的相关性
    2. 评论质量（长度和内容丰富度）
    3. 情感强度（极端情感更有代表性）
    4. 重复评论的代表性（重复度高的评论组选择代表）
    """
    try:
        if comments_df.empty:
            return pd.DataFrame()
        
        # 检测重复评论
        comments_df = detect_duplicate_comments(comments_df)
        
        # 计算每条评论的综合评分
        scores = []
        
        for idx, row in comments_df.iterrows():
            comment = row['comment_content']
            emotional_score = row['emotional_score']
            is_duplicate = row.get('is_duplicate', False)
            duplicate_count = row.get('duplicate_count', 1)
            
            # 相关性评分
            relevance_score = calculate_comment_relevance(comment, keywords)
            
            # 质量评分
            quality_score = calculate_comment_quality(comment)
            
            # 情感强度评分
            sentiment_strength = calculate_sentiment_strength(emotional_score)
            
            # 重复度加成：重复评论组的代表获得加成
            duplicate_bonus = 0
            if is_duplicate:
                # 重复度越高，加成越多，但有上限
                duplicate_bonus = min(duplicate_count * 0.1, 0.5)
            
            # 综合评分（加权组合）
            total_score = (
                relevance_score * 0.35 +
                quality_score * 0.30 +
                sentiment_strength * 0.20 +
                duplicate_bonus * 0.15
            )
            
            scores.append({
                'index': idx,
                'total_score': total_score,
                'relevance_score': relevance_score,
                'quality_score': quality_score,
                'sentiment_strength': sentiment_strength,
                'duplicate_count': duplicate_count,
                'is_duplicate': is_duplicate
            })
        
        # 按综合评分排序
        scores_df = pd.DataFrame(scores)
        scores_df = scores_df.sort_values(by='total_score', ascending=False)
        
        # 去重：对于重复评论组，只保留评分最高的一个
        selected_indices = set()
        duplicate_groups_handled = set()
        
        for _, score_row in scores_df.iterrows():
            idx = score_row['index']
            original_row = comments_df.iloc[idx]
            
            # 如果已经在已选集合中，跳过
            if idx in selected_indices:
                continue
            
            # 如果是重复评论，需要检查是否已经处理过该组
            if original_row.get('is_duplicate', False):
                # 找到该重复组的所有成员
                group_members = comments_df[
                    (comments_df['is_duplicate'] == True) & 
                    (comments_df['duplicate_count'] == original_row['duplicate_count'])
                ].index.tolist()
                
                # 检查该组是否已经处理过
                group_key = tuple(sorted(group_members))
                if group_key in duplicate_groups_handled:
                    continue
                
                # 标记该组已处理
                duplicate_groups_handled.add(group_key)
                
                # 从该组中选择评分最高的（当前这个就是最高的）
                selected_indices.add(idx)
            else:
                # 非重复评论，直接添加
                selected_indices.add(idx)
            
            # 达到要求数量后停止
            if len(selected_indices) >= top_n:
                break
        
        # 获取选中的评论
        elite_comments = comments_df.iloc[list(selected_indices)].copy()
        
        # 准备评分信息字典
        score_dict = {}
        for _, score_row in scores_df.iterrows():
            score_dict[score_row['index']] = {
                'total_score': score_row['total_score'],
                'relevance_score': score_row['relevance_score'],
                'quality_score': score_row['quality_score'],
                'sentiment_strength': score_row['sentiment_strength']
            }
        
        # 添加新列用于存储评分信息
        elite_comments['total_score'] = 0.0
        elite_comments['relevance_score'] = 0.0
        elite_comments['quality_score'] = 0.0
        elite_comments['sentiment_strength'] = 0.0
        
        # 填充评分信息
        for idx in elite_comments.index:
            if idx in score_dict:
                elite_comments.at[idx, 'total_score'] = score_dict[idx]['total_score']
                elite_comments.at[idx, 'relevance_score'] = score_dict[idx]['relevance_score']
                elite_comments.at[idx, 'quality_score'] = score_dict[idx]['quality_score']
                elite_comments.at[idx, 'sentiment_strength'] = score_dict[idx]['sentiment_strength']
        
        # 按综合评分排序
        elite_comments = elite_comments.sort_values(by='total_score', ascending=False)
        
        logger.info(f"筛选出 {len(elite_comments)} 条精评")
        
        return elite_comments
    except Exception as e:
        logger.error(f"筛选精评失败: {e}")
        return pd.DataFrame()


if __name__ == '__main__':
    # 初始化数据库
    init_database()

    # 获取百度API token
    mytoken = get_baidu_token()

    # 启动应用
    app.run(debug=True, port=5000, threaded=True)