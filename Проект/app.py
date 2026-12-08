from flask import Flask, render_template, request, redirect, url_for, session, flash
from models import db, User, Duty
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import date, timedelta, datetime
import os

app = Flask(__name__)

# --- Настройки ---
basedir = os.path.abspath(os.path.dirname(__file__))
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(basedir, 'dorm.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SECRET_KEY'] = 'super-secret-dorm-key'

db.init_app(app)

# Список доступных зон для уборки
ZONES = ["Кухня", "Коридор", "Душевая", "Туалет"]


def current_user():
    if 'user_id' not in session:
        return None
    return db.session.get(User, session['user_id'])


def check_debts():
    """Автоматически ставит долги тем, кто не убрался в прошедшие дни"""
    today = date.today()
    # Ищем просроченные задачи, которые еще не выполнены
    overdue_tasks = Duty.query.filter(Duty.date < today, Duty.status == 'planned').all()
    for task in overdue_tasks:
        task.status = 'overdue'
    if overdue_tasks:
        db.session.commit()


def get_calendar_days():
    """14 дней вперёд с данными о дежурствах по зонам"""
    check_debts()  # Проверяем долги перед отрисовкой

    today = date.today()
    end = today + timedelta(days=14)

    # Достаем все задачи на ближайшие 14 дней
    duties = Duty.query.filter(Duty.date >= today, Duty.date < end).all()

    # Группируем задачи по датам: {'2023-11-20': [Duty1, Duty2], ...}
    duties_by_date = {}
    for d in duties:
        if d.date not in duties_by_date:
            duties_by_date[d.date] = []
        duties_by_date[d.date].append(d)

    days = []
    for i in range(14):
        d = today + timedelta(days=i)
        day_duties = duties_by_date.get(d, [])

        # Формируем список зон для этого дня (даже если там пусто)
        zones_info = []
        for zone in ZONES:
            # Ищем, занята ли эта зона в этот день
            duty = next((x for x in day_duties if x.zone == zone), None)
            zones_info.append({
                'name': zone,
                'duty': duty
            })

        days.append({
            'date': d,
            'is_today': d == today,
            'zones': zones_info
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

    # Считаем долги текущего пользователя
    my_debts = Duty.query.filter_by(user_id=user.id, status='overdue').count()

    return render_template('index.html', user=user, days=get_calendar_days(), my_debts=my_debts)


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
        new_user = User(name=name, room_number=room, role='resident', password_hash=hashed_pw)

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
@app.route('/calendar/book/<iso_date>/<zone>', methods=['POST'])
def calendar_book(iso_date, zone):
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

    # Ищем запись на эту дату и зону
    duty = Duty.query.filter_by(date=d, zone=zone).first()

    if duty and duty.user_id:
        flash('Эта зона на данную дату уже занята', 'error')
        return redirect(url_for('index'))

    if not duty:
        duty = Duty(date=d, zone=zone)
        db.session.add(duty)

    duty.user_id = user.id
    duty.status = 'planned'
    db.session.commit()
    flash(f'Вы записаны на {zone} {d.strftime("%d.%m.%Y")}', 'success')
    return redirect(url_for('index'))


@app.route('/calendar/cancel/<int:duty_id>', methods=['POST'])
def calendar_cancel(duty_id):
    user = current_user()
    if not user:
        return redirect(url_for('login'))

    duty = db.session.get(Duty, duty_id)

    if duty.user_id != user.id:
        flash('Нельзя отменить чужое дежурство', 'error')
        return redirect(url_for('index'))

    # Если долг уже сгорел, отменять нельзя
    if duty.status == 'overdue':
        flash('Нельзя отменить просроченное дежурство (долг)', 'error')
        return redirect(url_for('index'))

    db.session.delete(duty)  # Проще удалить запись, чтобы зона стала свободной
    db.session.commit()
    flash('Запись отменена', 'success')
    return redirect(url_for('index'))


@app.route('/calendar/done/<int:duty_id>', methods=['POST'])
def calendar_done(duty_id):
    user = current_user()
    if not user:
        return redirect(url_for('login'))

    duty = db.session.get(Duty, duty_id)

    if duty.user_id != user.id:
        flash('Нет прав', 'error')
        return redirect(url_for('index'))

    duty.status = 'done'
    db.session.commit()
    flash('Дежурство выполнено!', 'success')
    return redirect(url_for('index'))


# =========================
#   АДМИН-ПАНЕЛЬ
# =========================
@app.route('/admin')
def admin_panel():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    if session.get('role') != 'admin':
        flash('Доступ только для администраторов', 'error')
        return redirect(url_for('index'))

    users = User.query.order_by(User.name).all()
    # Получаем все задачи, чтобы показать старосте
    all_tasks = Duty.query.order_by(Duty.date).all()

    stats = {
        'total': User.query.count(),
        'admins': User.query.filter_by(role='admin').count(),
        'residents': User.query.filter_by(role='resident').count(),
    }

    return render_template('admin.html', users=users, stats=stats,
                           current_user_id=session['user_id'],
                           tasks=all_tasks, zones=ZONES)


# --- МАРШРУТЫ ДЛЯ УПРАВЛЕНИЯ ПОЛЬЗОВАТЕЛЯМИ ---

@app.route('/admin/delete/<int:user_id>', methods=['POST'])
def admin_delete_user(user_id):
    if session.get('role') != 'admin':
        return redirect(url_for('index'))
    if user_id == session['user_id']:
        flash('Нельзя удалить самого себя', 'error')
        return redirect(url_for('admin_panel'))

    user = db.session.get(User, user_id)
    if user:
        db.session.delete(user)
        db.session.commit()
        flash(f'Пользователь {user.name} удалён', 'success')
    return redirect(url_for('admin_panel'))


@app.route('/admin/promote/<int:user_id>', methods=['POST'])
def admin_promote_user(user_id):
    if session.get('role') != 'admin':
        return redirect(url_for('index'))
    if user_id == session['user_id']:
        flash('Нельзя изменить свою собственную роль', 'error')
        return redirect(url_for('admin_panel'))

    user = db.session.get(User, user_id)
    if user:
        # Переключаем роль
        user.role = 'resident' if user.role == 'admin' else 'admin'
        db.session.commit()
        action = 'повышен до админа' if user.role == 'admin' else 'разжалован до жильца'
        flash(f'{user.name} {action}', 'success')
    return redirect(url_for('admin_panel'))


# --- МАРШРУТЫ ДЛЯ УПРАВЛЕНИЯ ЗАДАЧАМИ ---

@app.route('/admin/create_task', methods=['POST'])
def admin_create_task():
    if session.get('role') != 'admin':
        return redirect(url_for('index'))

    zone = request.form.get('zone')
    date_str = request.form.get('date')
    user_id = request.form.get('user_id')

    if not zone or not date_str:
        flash('Заполните зону и дату', 'error')
        return redirect(url_for('admin_panel'))

    task_date = datetime.strptime(date_str, '%Y-%m-%d').date()

    # Проверяем, нет ли уже такой задачи
    existing = Duty.query.filter_by(date=task_date, zone=zone).first()
    if existing:
        flash('Задача на эту дату и зону уже существует', 'error')
        return redirect(url_for('admin_panel'))

    # Если user_id пустой, ставим None (Свободно)
    new_task = Duty(date=task_date, zone=zone, user_id=user_id if user_id else None)
    db.session.add(new_task)
    db.session.commit()

    flash('Задача создана!', 'success')
    return redirect(url_for('admin_panel'))


@app.route('/admin/delete_task/<int:task_id>', methods=['POST'])
def admin_delete_task(task_id):
    if session.get('role') != 'admin':
        return redirect(url_for('index'))

    task = db.session.get(Duty, task_id)
    if task:
        db.session.delete(task)
        db.session.commit()
        flash('Запись удалена', 'success')
    return redirect(url_for('admin_panel'))


@app.route('/admin/forgive_debt/<int:task_id>', methods=['POST'])
def admin_forgive_debt(task_id):
    if session.get('role') != 'admin':
        return redirect(url_for('index'))

    task = db.session.get(Duty, task_id)
    if task and task.status == 'overdue':
        task.status = 'done'
        db.session.commit()
        flash('Долг прощен', 'success')
    return redirect(url_for('admin_panel'))


# =========================
#   ИНИЦИАЛИЗАЦИЯ БД
# =========================
def init_db():
    with app.app_context():
        db.create_all()
        print("Таблицы базы данных проверены/созданы.")


if __name__ == '__main__':
    init_db()
    app.run(debug=True)