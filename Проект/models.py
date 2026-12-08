from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), unique=True, nullable=False)
    room_number = db.Column(db.String(10), nullable=False)
    role = db.Column(db.String(20), default='resident', nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)


class Duty(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    date = db.Column(db.Date, nullable=False)  # Убрали unique=True
    zone = db.Column(db.String(50), nullable=False)  # Новая зона (Кухня, Коридор)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)

    # Статусы: 'planned' (запланировано), 'done' (выполнено), 'overdue' (долг)
    status = db.Column(db.String(20), default='planned', nullable=False)

    user = db.relationship('User', backref='duties')