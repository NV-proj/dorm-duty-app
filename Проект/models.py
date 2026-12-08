from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

db = SQLAlchemy()


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), unique=True, nullable=False)
    room_number = db.Column(db.String(10), nullable=False)
    role = db.Column(db.String(20), default='resident', nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)


class Duty(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    date = db.Column(db.Date, nullable=False)
    zone = db.Column(db.String(50), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    status = db.Column(db.String(20), default='planned', nullable=False)  # planned | done | overdue
    photo_filename = db.Column(db.String(255), nullable=True)
    user = db.relationship('User', backref='duties')

    __table_args__ = (
        db.UniqueConstraint('date', 'zone', name='uq_duty_date_zone'),
    )


class Message(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    content = db.Column(db.Text, nullable=True)
    photo_filename = db.Column(db.String(255), nullable=True)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    user = db.relationship('User', backref='messages')