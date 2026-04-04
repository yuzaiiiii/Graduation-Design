"""
Flask应用主入口
"""
import time
import threading
from flask import Flask, render_template, request, redirect, url_for, send_from_directory, session, flash
from config.settings import Config
from logger.app_logger import logger
from database.operations import init_database
from modules.auth import register_user, login_user, logout_user, login_required
from modules.crawler import MovieCrawler
from modules.visualization import generate_all_visualizations
from utils.baidu_api import get_baidu_token


app = Flask(__name__)
app.secret_key = Config.SECRET_KEY


current_movie_name = ""


@app.route('/register', methods=['GET', 'POST'])
def register():
    """
    用户注册路由
    """
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']
        confirm_password = request.form['confirm_password']

        if password != confirm_password:
            flash('两次输入的密码不一致', 'danger')
            return render_template('register.html')

        success, message = register_user(username, email, password)
        if success:
            flash(message, 'success')
            return redirect(url_for('login'))
        else:
            flash(message, 'danger')

    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    """
    用户登录路由
    """
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        success, result = login_user(username, password)
        if success:
            session['user_id'] = result['id']
            session['username'] = result['username']
            flash('登录成功！', 'success')
            return redirect(url_for('index'))
        else:
            flash(result, 'danger')

    return render_template('login.html')


@app.route('/logout')
def logout():
    """
    用户登出路由
    """
    logout_user()
    flash('您已成功注销', 'success')
    return redirect(url_for('login'))


@app.route('/', methods=['GET', 'POST'])
@login_required
def index():
    """
    首页路由
    """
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
            if num_pages > Config.MAX_PAGES:
                num_pages = Config.MAX_PAGES
        except ValueError:
            return render_template('index.html', error="请输入有效的页数")

        try:
            from database.connection import get_db_connection
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO crawl_history (user_id, movie_url, movie_name, num_pages) VALUES (%s, %s, %s, %s)",
                (session['user_id'], movie_url, "爬取中...", num_pages)
            )
            conn.commit()
            conn.close()
        except Exception as e:
            logger.error(f"保存爬取历史错误: {e}")

        current_movie_name = ""

        def run_crawler_thread():
            global current_movie_name
            crawler = MovieCrawler()
            df, all_comments = crawler.run(movie_url, num_pages)
            if df is not None and all_comments is not None:
                current_movie_name = crawler.current_movie_name
                generate_all_visualizations(df, all_comments)

        thread = threading.Thread(target=run_crawler_thread)
        thread.start()
        logger.info(f"启动爬虫线程: {movie_url}")

        return redirect(url_for('results'))

    return render_template('index.html', username=session.get('username', ''))


@app.route('/results')
@login_required
def results():
    """
    结果页路由
    """
    global current_movie_name
    timestamp = int(time.time())
    return render_template('results.html', timestamp=timestamp, movie_name=current_movie_name)


@app.route('/static/<path:filename>')
def static_files(filename):
    """
    静态文件路由
    """
    return send_from_directory('static', filename)


if __name__ == '__main__':
    init_database()
    mytoken = get_baidu_token()
    app.run(debug=Config.DEBUG, port=Config.PORT, threaded=True)
