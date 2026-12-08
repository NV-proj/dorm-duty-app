from flask import Flask, render_template, request, redirect, url_for, session, flash
from models import db, User, Duty, Message
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from datetime import date, timedelta, datetime
import os
import uuid

app = Flask(__name__)

# --- Настройки ---
basedir = os.path.abspath(os.path.dirname(__file__))
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(basedir, 'dorm.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SECRET_KEY'] = 'super-secret-dorm-key'

# Настройки для загрузки фото
app.config['UPLOAD_FOLDER'] = os.path.join(basedir, 'static', 'uploads')
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16 MB

db.init_app(app)

ZONES = ["Кухня", "Коридор", "Душевая", "Туалет"]


def current_user():
    if 'user_id' not in session:
        return None
    return db.session.get(User, session['user_id'])


def check_debts():
    today = date.today()
    overdue_tasks = Duty.query.filter(Duty.date < today, Duty.status == 'planned').all()
    for task in overdue_tasks:
        task.status = 'overdue'
    if overdue_tasks:
        db.session.commit()


def get_calendar_days():
    check_debts()
    today = date.today()
    end = today + timedelta(days=14)
    duties = Duty.query.filter(Duty.date >= today, Duty.date < end).all()

    duties_by_date = {}
    for d in duties:
        if d.date not in duties_by_date:
            duties_by_date[d.date] = []
        duties_by_date[d.date].append(d)

    days = []
    for i in range(14):
        d = today + timedelta(days=i)
        day_duties = duties_by_date.get(d, [])
        zones_info = []
        for zone in ZONES:
            duty = next((x for x in day_duties if x.zone == zone), None)
            zones_info.append({'name': zone, 'duty': duty})
        days.append({'date': d, 'is_today': d == today, 'zones': zones_info})
    return days


# =========================
#   ГЛАВНАЯ (календарь)
# =========================
@app.route('/')
def index():
    user = current_user()
    if not user:
        return redirect(url_for('login'))

    my_debts = Duty.query.filter_by(user_id=user.id, status='overdue').count()
    today = date.today()

    upcoming_duties = Duty.query.filter(
        Duty.date >= today,
        Duty.user_id == user.id,
        Duty.status == 'planned'
    ).order_by(Duty.date).limit(3).all()

    start_of_week = today - timedelta(days=today.weekday())
    end_of_week = start_of_week + timedelta(days=6)
    this_week_duties = Duty.query.filter(
        Duty.date >= start_of_week,
        Duty.date <= end_of_week,
        Duty.user_id == user.id
    ).all()

    return render_template('index.html', user=user, days=get_calendar_days(),
                           my_debts=my_debts, upcoming_duties=upcoming_duties,
                           this_week_duties=this_week_duties)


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
    if not user: return redirect(url_for('login'))
    try:
        d = date.fromisoformat(iso_date)
    except ValueError:
        return redirect(url_for('index'))
    if d < date.today(): return redirect(url_for('index'))

    duty = Duty.query.filter_by(date=d, zone=zone).first()
    if duty and duty.user_id: return redirect(url_for('index'))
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
    if not user: return redirect(url_for('login'))
    duty = db.session.get(Duty, duty_id)
    if duty.user_id != user.id: return redirect(url_for('index'))
    if duty.status == 'overdue': return redirect(url_for('index'))
    db.session.delete(duty)
    db.session.commit()
    return redirect(url_for('index'))


@app.route('/calendar/done/<int:duty_id>', methods=['POST'])
def calendar_done(duty_id):
    user = current_user()
    if not user: return redirect(url_for('login'))

    duty = db.session.get(Duty, duty_id)
    if duty.user_id != user.id: return redirect(url_for('index'))

    if 'photo' not in request.files:
        flash('Файл не выбран', 'error')
        return redirect(url_for('index'))

    file = request.files['photo']
    if file.filename == '':
        flash('Файл не выбран', 'error')
        return redirect(url_for('index'))

    if file:
        filename = secure_filename(file.filename)
        unique_filename = str(uuid.uuid4()) + "_" + filename
        file.save(os.path.join(app.config['UPLOAD_FOLDER'], unique_filename))

        duty.photo_filename = unique_filename
        duty.status = 'done'
        db.session.commit()
        flash('Дежурство выполнено! Фотоотчет загружен.', 'success')

    return redirect(url_for('index'))


# =========================
#   ЧАТ
# =========================
@app.route('/chat', methods=['GET', 'POST'])
def chat():
    user = current_user()
    if not user: return redirect(url_for('login'))
    if request.method == 'POST':
        content = request.form.get('content')
        if content and content.strip():
            new_msg = Message(content=content.strip(), user_id=user.id)
            db.session.add(new_msg)
            db.session.commit()
        return redirect(url_for('chat'))
    messages = Message.query.order_by(Message.timestamp.asc()).all()
    return render_template('chat.html', user=user, messages=messages)


# =========================
#   АДМИН-ПАНЕЛЬ
# =========================
@app.route('/admin')
def admin_panel():
    if session.get('role') != 'admin': return redirect(url_for('index'))
    users = User.query.order_by(User.name).all()
    all_tasks = Duty.query.order_by(Duty.date).all()
    stats = {
        'total': User.query.count(),
        'admins': User.query.filter_by(role='admin').count(),
        'residents': User.query.filter_by(role='resident').count(),
    }
    return render_template('admin.html', users=users, stats=stats,
                           current_user_id=session['user_id'], tasks=all_tasks, zones=ZONES)


@app.route('/admin/delete/<int:user_id>', methods=['POST'])
def admin_delete_user(user_id):
    if session.get('role') != 'admin' or user_id == session['user_id']: return redirect(url_for('admin_panel'))
    user = db.session.get(User, user_id)
    if user:
        db.session.delete(user)
        db.session.commit()
    return redirect(url_for('admin_panel'))


@app.route('/admin/promote/<int:user_id>', methods=['POST'])
def admin_promote_user(user_id):
    if session.get('role') != 'admin' or user_id == session['user_id']: return redirect(url_for('admin_panel'))
    user = db.session.get(User, user_id)
    if user:
        user.role = 'resident' if user.role == 'admin' else 'admin'
        db.session.commit()
    return redirect(url_for('admin_panel'))


@app.route('/admin/create_task', methods=['POST'])
def admin_create_task():
    if session.get('role') != 'admin': return redirect(url_for('index'))
    zone = request.form.get('zone')
    date_str = request.form.get('date')
    user_id = request.form.get('user_id')
    if zone and date_str:
        task_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        existing = Duty.query.filter_by(date=task_date, zone=zone).first()
        if not existing:
            new_task = Duty(date=task_date, zone=zone, user_id=user_id if user_id else None)
            db.session.add(new_task)
            db.session.commit()
    return redirect(url_for('admin_panel'))


@app.route('/admin/delete_task/<int:task_id>', methods=['POST'])
def admin_delete_task(task_id):
    if session.get('role') != 'admin': return redirect(url_for('index'))
    task = db.session.get(Duty, task_id)
    if task:
        db.session.delete(task)
        db.session.commit()
    return redirect(url_for('admin_panel'))


@app.route('/admin/forgive_debt/<int:task_id>', methods=['POST'])
def admin_forgive_debt(task_id):
    if session.get('role') != 'admin': return redirect(url_for('index'))
    task = db.session.get(Duty, task_id)
    if task and task.status == 'overdue':
        task.status = 'done'
        db.session.commit()
    return redirect(url_for('admin_panel'))


# =========================
#   ИНИЦИАЛИЗАЦИЯ БД
# =========================
def init_db():
    with app.app_context():
        db.create_all()


if __name__ == '__main__':
    init_db()
    app.run(debug=True, host='0.0.0.0', port=5000)