from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
from models import User
from utils import logger


auth_bp = Blueprint('auth', __name__)


@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    """用户注册"""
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

        import re
        if not re.match(r'^[\w]{3,20}$', username):
            flash('用户名只能包含字母、数字和下划线，长度3-20个字符', 'danger')
            return render_template('register.html')

        # 检查用户名是否已存在
        existing_user = User.get_user_by_username(username)
        if existing_user:
            flash('用户名已存在，请选择其他用户名', 'danger')
            return render_template('register.html')

        # 检查邮箱是否已存在
        existing_email = User.get_user_by_email(email)
        if existing_email:
            flash('邮箱已被注册，请使用其他邮箱', 'danger')
            return render_template('register.html')

        # 创建新用户
        password_hash = generate_password_hash(password)
        if User.create_user(username, email, password_hash):
            flash('注册成功！请登录', 'success')
            return redirect(url_for('auth.login'))
        else:
            flash('注册失败，请稍后重试', 'danger')
            return render_template('register.html')

    return render_template('register.html')


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    """用户登录"""
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        user = User.get_user_by_username(username)
        if user and check_password_hash(user['password_hash'], password):
            # 登录成功
            session['user_id'] = user['id']
            session['username'] = user['username']

            # 更新最后登录时间
            User.update_last_login(user['id'])

            flash('登录成功！', 'success')
            return redirect(url_for('main.index'))
        else:
            flash('用户名或密码错误', 'danger')

    return render_template('login.html')


@auth_bp.route('/logout')
def logout():
    """用户注销"""
    session.pop('user_id', None)
    session.pop('username', None)
    flash('您已成功注销', 'success')
    return redirect(url_for('auth.login'))
