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
    date = db.Column(db.Date, nullable=False, unique=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    description = db.Column(db.String(200), default='Уборка')
    done = db.Column(db.Boolean, default=False, nullable=False)
    user = db.relationship('User', backref='duties')