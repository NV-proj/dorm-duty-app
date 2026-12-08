from flask import Flask, render_template, request, redirect, url_for, session, flash
from models import db, User, Duty, Message
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import date, timedelta
from uuid import uuid4
import os

app = Flask(__name__)

# --- Настройки ---
basedir = os.path.abspath(os.path.dirname(__file__))
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(basedir, 'dorm.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SECRET_KEY'] = 'super-secret-dorm-key'
app.config['UPLOAD_FOLDER'] = os.path.join(basedir, 'static', 'uploads')
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16 MB

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

db.init_app(app)


# =========================
#   КОНСТАНТЫ И ХЕЛПЕРЫ
# =========================
ZONES = ['Кухня', 'Коридор', 'Ванная', 'Туалет', 'Комната отдыха']


def current_user():
    if 'user_id' not in session:
        return None
    return User.query.get(session['user_id'])


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def save_upload(file):
    """Сохраняет загруженный файл, возвращает имя или None."""
    if not file or not file.filename:
        return None
    if not allowed_file(file.filename):
        return None
    ext = file.filename.rsplit('.', 1)[1].lower()
    unique_name = f"{uuid4().hex}.{ext}"
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], unique_name)
    file.save(filepath)
    return unique_name


def mark_overdue():
    """Переводит просроченные запланированные дежурства в статус overdue."""
    today = date.today()
    overdue = Duty.query.filter(Duty.date < today, Duty.status == 'planned').all()
    for d in overdue:
        d.status = 'overdue'
    if overdue:
        db.session.commit()


def get_calendar_days():
    """14 дней с зонами."""
    today = date.today()
    end = today + timedelta(days=14)
    duties = Duty.query.filter(Duty.date >= today, Duty.date < end).all()
    by_key = {(d.date, d.zone): d for d in duties}

    days = []
    for i in range(14):
        d = today + timedelta(days=i)
        zones_info = [
            {'name': zone, 'duty': by_key.get((d, zone))}
            for zone in ZONES
        ]
        days.append({
            'date': d,
            'is_today': d == today,
            'zones': zones_info,
        })
    return days


# =========================
#   ГЛАВНАЯ
# =========================
@app.route('/')
def index():
    user = current_user()
    if not user:
        return redirect(url_for('login'))

    mark_overdue()

    today = date.today()
    week_start = today - timedelta(days=today.weekday())
    week_end = week_start + timedelta(days=7)

    my_debts = Duty.query.filter_by(user_id=user.id, status='overdue').count()

    upcoming_duties = Duty.query.filter(
        Duty.user_id == user.id,
        Duty.date >= today,
        Duty.status == 'planned'
    ).order_by(Duty.date).limit(5).all()

    this_week_duties = Duty.query.filter(
        Duty.user_id == user.id,
        Duty.date >= week_start,
        Duty.date < week_end
    ).order_by(Duty.date).all()

    return render_template(
        'index.html',
        user=user,
        days=get_calendar_days(),
        my_debts=my_debts,
        upcoming_duties=upcoming_duties,
        this_week_duties=this_week_duties,
    )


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

        new_user = User(
            name=name,
            room_number=room,
            role='resident',
            password_hash=generate_password_hash(password)
        )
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
#   КАЛЕНДАРЬ — ДЕЙСТВИЯ
# =========================
@app.route('/calendar/book/<iso_date>', methods=['POST'])
def calendar_book(iso_date):
    user = current_user()
    if not user:
        return redirect(url_for('login'))

    zone = request.form.get('zone') or request.args.get('zone')
    if not zone or zone not in ZONES:
        flash('Неверная зона', 'error')
        return redirect(url_for('index'))

    try:
        d = date.fromisoformat(iso_date)
    except ValueError:
        flash('Неверная дата', 'error')
        return redirect(url_for('index'))

    if d < date.today():
        flash('Нельзя записаться на прошедшую дату', 'error')
        return redirect(url_for('index'))

    duty = Duty.query.filter_by(date=d, zone=zone).first()
    if duty and duty.user_id:
        flash('Это место уже занято', 'error')
        return redirect(url_for('index'))

    if not duty:
        duty = Duty(date=d, zone=zone)
        db.session.add(duty)

    duty.user_id = user.id
    duty.status = 'planned'
    duty.photo_filename = None
    db.session.commit()
    flash(f'Вы записаны: {d.strftime("%d.%m.%Y")} — {zone}', 'success')
    return redirect(url_for('index'))


@app.route('/calendar/cancel/<int:duty_id>', methods=['POST'])
def calendar_cancel(duty_id):
    user = current_user()
    if not user:
        return redirect(url_for('login'))

    duty = Duty.query.get_or_404(duty_id)
    if duty.user_id != user.id:
        flash('Нет прав', 'error')
        return redirect(url_for('index'))

    duty.user_id = None
    duty.status = 'planned'
    duty.photo_filename = None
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

    photo = request.files.get('photo')
    filename = save_upload(photo)
    if not filename:
        flash('Не удалось загрузить фото (png/jpg/jpeg/gif/webp)', 'error')
        return redirect(url_for('index'))

    duty.photo_filename = filename
    duty.status = 'done'
    db.session.commit()
    flash('Дежурство выполнено! Фото сохранено 📷', 'success')
    return redirect(url_for('index'))


# =========================
#   ЧАТ
# =========================
@app.route('/chat')
def chat():
    user = current_user()
    if not user:
        return redirect(url_for('login'))
    messages = Message.query.order_by(Message.timestamp.asc()).limit(200).all()
    return render_template('chat.html', user=user, messages=messages)


@app.route('/chat/send', methods=['POST'])
def chat_send():
    user = current_user()
    if not user:
        return redirect(url_for('login'))

    content = (request.form.get('content') or '').strip()
    photo = request.files.get('photo')
    filename = save_upload(photo)

    if not content and not filename:
        flash('Сообщение пустое', 'error')
        return redirect(url_for('chat'))

    if len(content) > 1000:
        content = content[:1000]

    msg = Message(
        user_id=user.id,
        content=content or None,
        photo_filename=filename
    )
    db.session.add(msg)
    db.session.commit()
    return redirect(url_for('chat'))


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

    mark_overdue()

    users = User.query.order_by(User.name).all()
    stats = {
        'total': User.query.count(),
        'admins': User.query.filter_by(role='admin').count(),
        'residents': User.query.filter_by(role='resident').count(),
    }

    # Все задачи, кроме далёкого будущего
    tasks = Duty.query.filter(
        Duty.date >= date.today() - timedelta(days=30)
    ).order_by(Duty.date.desc()).all()

    return render_template(
        'admin.html',
        users=users,
        stats=stats,
        tasks=tasks,
        zones=ZONES,
        current_user_id=session['user_id'],
    )


@app.route('/admin/create_task', methods=['POST'])
def admin_create_task():
    if session.get('role') != 'admin':
        flash('Доступ только для администраторов', 'error')
        return redirect(url_for('index'))

    try:
        d = date.fromisoformat(request.form['date'])
    except (ValueError, KeyError):
        flash('Неверная дата', 'error')
        return redirect(url_for('admin_panel'))

    zone = request.form.get('zone')
    if zone not in ZONES:
        flash('Неверная зона', 'error')
        return redirect(url_for('admin_panel'))

    user_id_raw = request.form.get('user_id')
    user_id = int(user_id_raw) if user_id_raw else None

    duty = Duty.query.filter_by(date=d, zone=zone).first()
    if not duty:
        duty = Duty(date=d, zone=zone, status='planned')
        db.session.add(duty)

    duty.user_id = user_id
    duty.status = 'planned'
    duty.photo_filename = None
    db.session.commit()
    flash('Задача создана', 'success')
    return redirect(url_for('admin_panel'))


@app.route('/admin/delete_task/<int:task_id>', methods=['POST'])
def admin_delete_task(task_id):
    if session.get('role') != 'admin':
        flash('Доступ только для администраторов', 'error')
        return redirect(url_for('index'))

    duty = Duty.query.get_or_404(task_id)
    db.session.delete(duty)
    db.session.commit()
    flash('Задача удалена', 'success')
    return redirect(url_for('admin_panel'))


@app.route('/admin/forgive_debt/<int:task_id>', methods=['POST'])
def admin_forgive_debt(task_id):
    if session.get('role') != 'admin':
        flash('Доступ только для администраторов', 'error')
        return redirect(url_for('index'))

    duty = Duty.query.get_or_404(task_id)
    duty.user_id = None
    duty.status = 'planned'
    duty.photo_filename = None
    db.session.commit()
    flash('Долг прощён', 'success')
    return redirect(url_for('admin_panel'))


@app.route('/admin/delete/<int:user_id>', methods=['POST'])
def admin_delete_user(user_id):
    if session.get('role') != 'admin':
        flash('Доступ только для администраторов', 'error')
        return redirect(url_for('index'))

    if user_id == session['user_id']:
        flash('Нельзя удалить самого себя', 'error')
        return redirect(url_for('admin_panel'))

    user = User.query.get_or_404(user_id)
    name = user.name
    db.session.delete(user)
    db.session.commit()
    flash(f'Пользователь {name} удалён', 'success')
    return redirect(url_for('admin_panel'))


@app.route('/admin/promote/<int:user_id>', methods=['POST'])
def admin_promote_user(user_id):
    if session.get('role') != 'admin':
        flash('Доступ только для администраторов', 'error')
        return redirect(url_for('index'))

    if user_id == session['user_id']:
        flash('Нельзя изменить свою роль', 'error')
        return redirect(url_for('admin_panel'))

    user = User.query.get_or_404(user_id)
    user.role = 'resident' if user.role == 'admin' else 'admin'
    db.session.commit()

    action = 'повышен до админа' if user.role == 'admin' else 'разжалован до жильца'
    flash(f'{user.name} {action}', 'success')
    return redirect(url_for('admin_panel'))


# =========================
#   ОБРАБОТКА ОШИБОК
# =========================
@app.errorhandler(413)
def too_large(e):
    flash('Файл слишком большой (макс. 16 МБ)', 'error')
    return redirect(request.referrer or url_for('index'))


# =========================
#   ИНИЦИАЛИЗАЦИЯ БД
# =========================
def init_db():
    with app.app_context():
        db.create_all()
        if not User.query.first():
            admin = User(
                name="admin",
                room_number="301",
                role="admin",
                password_hash=generate_password_hash("12345")
            )
            db.session.add(admin)
            db.session.commit()
            print("База создана. Тестовый юзер: admin / 12345")


if __name__ == '__main__':
    init_db()
    app.run(debug=True)