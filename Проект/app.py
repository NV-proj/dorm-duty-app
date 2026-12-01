from flask import Flask, render_template, request, redirect, url_for, session, flash
from models import db, User
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
import os

app = Flask(__name__)

# --- Настройки ---
basedir = os.path.abspath(os.path.dirname(__file__))
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(basedir, 'dorm.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SECRET_KEY'] = 'super-secret-dorm-key'  # Нужен для сессий

db.init_app(app)


# =========================
#   ГЛАВНАЯ
# =========================
@app.route('/')
def index():
    # Защита: если нет сессии, кидаем на логин
    if 'user_id' not in session:
        return redirect(url_for('login'))

    # Берём актуальные данные пользователя из БД
    user = User.query.get(session['user_id'])

    # Если пользователя удалили, пока он был в сессии — чистим сессию
    if not user:
        session.clear()
        return redirect(url_for('login'))

    return render_template('index.html', user=user, hour=datetime.now().hour)


# =========================
#   АВТОРИЗАЦИЯ
# =========================
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        name = request.form['name']
        password = request.form['password']

        user = User.query.filter_by(name=name).first()

        if user and check_password_hash(user.password_hash, password):
            # Создаем сессию
            session['user_id'] = user.id
            session['user_name'] = user.name
            session['role'] = user.role
            return redirect(url_for('index'))
        else:
            flash('Неверное имя или пароль', 'error')

    return render_template('login.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form['name']
        room = request.form['room_number']
        password = request.form['password']

        # Проверка на существование
        if User.query.filter_by(name=name).first():
            flash('Пользователь с таким именем уже существует', 'error')
            return redirect(url_for('register'))

        # Хеширование пароля и сохранение
        hashed_pw = generate_password_hash(password)
        new_user = User(name=name, room_number=room, role='resident',
                        password_hash=hashed_pw)

        db.session.add(new_user)
        db.session.commit()

        flash('Регистрация успешна! Теперь войдите.', 'success')
        return redirect(url_for('login'))

    return render_template('register.html')


@app.route('/logout')
def logout():
    session.clear()  # Очищаем сессию
    return redirect(url_for('login'))


# =========================
#   АДМИН-ПАНЕЛЬ
# =========================
@app.route('/admin')
def admin_panel():
    # Защита: только для админов
    if 'user_id' not in session:
        return redirect(url_for('login'))
    if session.get('role') != 'admin':
        flash('Доступ только для администраторов', 'error')
        return redirect(url_for('index'))

    users = User.query.order_by(User.name).all()

    stats = {
        'total': User.query.count(),
        'admins': User.query.filter_by(role='admin').count(),
        'residents': User.query.filter_by(role='resident').count(),
    }

    return render_template('admin.html', users=users, stats=stats,
                           current_user_id=session['user_id'])


@app.route('/admin/delete/<int:user_id>', methods=['POST'])
def admin_delete_user(user_id):
    # Защита
    if session.get('role') != 'admin':
        flash('Доступ только для администраторов', 'error')
        return redirect(url_for('index'))

    # Нельзя удалить самого себя
    if user_id == session['user_id']:
        flash('Нельзя удалить самого себя', 'error')
        return redirect(url_for('admin_panel'))

    user = User.query.get(user_id)
    if not user:
        flash('Пользователь не найден', 'error')
        return redirect(url_for('admin_panel'))

    name = user.name
    db.session.delete(user)
    db.session.commit()
    flash(f'Пользователь {name} удалён', 'success')
    return redirect(url_for('admin_panel'))


@app.route('/admin/promote/<int:user_id>', methods=['POST'])
def admin_promote_user(user_id):
    # Защита
    if session.get('role') != 'admin':
        flash('Доступ только для администраторов', 'error')
        return redirect(url_for('index'))

    user = User.query.get(user_id)
    if not user:
        flash('Пользователь не найден', 'error')
        return redirect(url_for('admin_panel'))

    # Нельзя понизить самого себя (иначе останешься без прав)
    if user_id == session['user_id']:
        flash('Нельзя изменить свою собственную роль', 'error')
        return redirect(url_for('admin_panel'))

    # Переключаем роль: admin <-> resident
    user.role = 'resident' if user.role == 'admin' else 'admin'
    db.session.commit()

    action = 'повышен до админа' if user.role == 'admin' else 'разжалован до жильца'
    flash(f'{user.name} {action}', 'success')
    return redirect(url_for('admin_panel'))


# =========================
#   ИНИЦИАЛИЗАЦИЯ БД
# =========================
def init_db():
    with app.app_context():
        db.create_all()
        if not User.query.first():
            admin = User(name="admin", room_number="301", role="admin",
                         password_hash=generate_password_hash("12345"))
            db.session.add(admin)
            db.session.commit()
            print("База создана. Тестовый юзер: admin / 12345")


if __name__ == '__main__':
    init_db()
    app.run(debug=True)