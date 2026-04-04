import time
from flask import Blueprint, render_template, request, redirect, url_for, session, flash, send_from_directory
from functools import wraps
from services import crawler_service
from models import CrawlHistory
from utils import logger


main_bp = Blueprint('main', __name__)


def login_required(f):
    """登录装饰器"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('请先登录', 'warning')
            return redirect(url_for('auth.login'))
        return f(*args, **kwargs)

    return decorated_function


@main_bp.route('/', methods=['GET', 'POST'])
@login_required
def index():
    """主页"""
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
        CrawlHistory.create_history(session['user_id'], movie_url, "爬取中...", num_pages)

        # 启动爬虫
        crawler_service.run_crawler(movie_url, num_pages)
        return redirect(url_for('main.results'))

    return render_template('index.html', username=session.get('username', ''))


@main_bp.route('/results')
@login_required
def results():
    """结果页面"""
    movie_name = crawler_service.get_current_movie_name()
    timestamp = int(time.time())  # 生成时间戳防止缓存
    return render_template('results.html', timestamp=timestamp, movie_name=movie_name)


@main_bp.route('/static/<path:filename>')
def static_files(filename):
    """静态文件服务"""
    return send_from_directory('static', filename)
