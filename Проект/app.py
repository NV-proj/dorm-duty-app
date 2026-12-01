from flask import Flask, render_template, request, redirect, url_for, session, flash
from models import db, User, Duty
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import date, timedelta
import os

app = Flask(__name__)

# --- Настройки ---
basedir = os.path.abspath(os.path.dirname(__file__))
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(basedir, 'dorm.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SECRET_KEY'] = 'super-secret-dorm-key'

db.init_app(app)


def current_user():
    if 'user_id' not in session:
        return None
    return User.query.get(session['user_id'])


def get_calendar_days():
    """14 дней вперёд с данными о дежурствах"""
    today = date.today()
    end = today + timedelta(days=14)

    existing = {d.date: d for d in Duty.query.filter(
        Duty.date >= today, Duty.date < end
    ).all()}

    days = []
    for i in range(14):
        d = today + timedelta(days=i)
        days.append({
            'date': d,
            'duty': existing.get(d),
            'is_today': d == today,
        })
    return days


# =========================
#   ГЛАВНАЯ (календарь)
# =========================
@app.route('/')
def index():
    user = current_user()
    if not user:
        return redirect(url_for('login'))
    return render_template('index.html', user=user, days=get_calendar_days())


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

        if User.query.filter_by(name=name).first():
            flash('Пользователь с таким именем уже существует', 'error')
            return redirect(url_for('register'))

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
    session.clear()
    return redirect(url_for('login'))


# =========================
#   КАЛЕНДАРЬ (действия)
# =========================
@app.route('/calendar/book/<iso_date>', methods=['POST'])
def calendar_book(iso_date):
    user = current_user()
    if not user:
        return redirect(url_for('login'))

    try:
        d = date.fromisoformat(iso_date)
    except ValueError:
        flash('Неверная дата', 'error')
        return redirect(url_for('index'))

    if d < date.today():
        flash('Нельзя записаться на прошедшую дату', 'error')
        return redirect(url_for('index'))

    duty = Duty.query.filter_by(date=d).first()
    if duty and duty.user_id:
        flash('Эта дата уже занята', 'error')
        return redirect(url_for('index'))

    if not duty:
        duty = Duty(date=d)
        db.session.add(duty)

    duty.user_id = user.id
    duty.done = False
    db.session.commit()
    flash(f'Вы записаны на {d.strftime("%d.%m.%Y")}', 'success')
    return redirect(url_for('index'))


@app.route('/calendar/cancel/<int:duty_id>', methods=['POST'])
def calendar_cancel(duty_id):
    user = current_user()
    if not user:
        return redirect(url_for('login'))

    duty = Duty.query.get_or_404(duty_id)

    if duty.user_id != user.id:
        flash('Нельзя отменить чужое дежурство', 'error')
        return redirect(url_for('index'))

    duty.user_id = None
    duty.done = False
    db.session.commit()
    flash('Запись отменена', 'success')
    return redirect(url_for('index'))


@app.route('/calendar/done/<int:duty_id>', methods=['POST'])
def calendar_done(duty_id):
    user = current_user()
    if not user:
        return redirect(url_for('login'))

    duty = Duty.query.get_or_404(duty_id)

    if duty.user_id != user.id:
        flash('Нет прав', 'error')
        return redirect(url_for('index'))

    duty.done = not duty.done
    db.session.commit()
    flash('Статус обновлён', 'success')
    return redirect(url_for('index'))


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