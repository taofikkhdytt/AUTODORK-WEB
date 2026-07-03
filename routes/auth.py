from flask import Blueprint, render_template, redirect, url_for, request, flash
from flask_login import login_user, logout_user, login_required
from models import User

auth = Blueprint('auth', __name__)


@auth.route('/', methods=['GET', 'POST'])
@auth.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')

        user = User.query.filter_by(username=username).first()

        if not user or not user.check_password(password):
            flash('Username atau password salah!', 'danger')
            return redirect(url_for('auth.login'))

        login_user(user)
        return redirect(url_for('dashboard.index'))

    return render_template('login.html')


@auth.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('auth.login'))


from functools import wraps
from flask import abort
from flask_login import current_user as cu

def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if current_user.role != 'admin':
            abort(403)
        return f(*args, **kwargs)
    return decorated


@auth.route('/users')
@login_required
def users():
    from models import User
    all_users = User.query.all()
    return render_template('users.html', user=cu, all_users=all_users)


@auth.route('/users/add', methods=['POST'])
@login_required
def add_user():
    from models import User
    from app import db
    username = request.form.get('username', '').strip()
    password = request.form.get('password', '').strip()
    role = request.form.get('role', 'analyst')

    if not username or not password:
        flash('Username dan password tidak boleh kosong!', 'danger')
        return redirect(url_for('auth.users'))

    existing = User.query.filter_by(username=username).first()
    if existing:
        flash(f'Username {username} sudah ada!', 'danger')
        return redirect(url_for('auth.users'))

    new_user = User(username=username, role=role)
    new_user.set_password(password)
    db.session.add(new_user)
    db.session.commit()
    flash(f'User {username} berhasil ditambahkan!', 'success')
    return redirect(url_for('auth.users'))


@auth.route('/users/delete/<int:user_id>', methods=['POST'])
@login_required
def delete_user(user_id):
    from models import User
    from app import db
    if user_id == current_user.id:
        flash('Tidak bisa hapus akun sendiri!', 'danger')
        return redirect(url_for('auth.users'))

    user = User.query.get(user_id)
    if user:
        db.session.delete(user)
        db.session.commit()
        flash(f'User {user.username} berhasil dihapus!', 'success')
    return redirect(url_for('auth.users'))


@auth.route('/users/change-password/<int:user_id>', methods=['POST'])
@login_required
def change_password(user_id):
    from models import User
    from app import db
    new_password = request.form.get('new_password', '').strip()

    if not new_password:
        flash('Password baru tidak boleh kosong!', 'danger')
        return redirect(url_for('auth.users'))

    user = User.query.get(user_id)
    if user:
        user.set_password(new_password)
        db.session.commit()
        flash(f'Password {user.username} berhasil diubah!', 'success')
    return redirect(url_for('auth.users'))
