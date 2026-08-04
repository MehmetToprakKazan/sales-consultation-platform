from .database import db
from datetime import datetime


class EmailRecipient(db.Model):
    __tablename__ = 'email_recipients'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    role = db.Column(db.String(50))  # manager, supervisor, etc.
    is_active = db.Column(db.Boolean, default=True)
    notify_on_buy = db.Column(db.Boolean, default=True)
    notify_on_sell = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'email': self.email,
            'role': self.role,
            'is_active': self.is_active,
            'notify_on_buy': self.notify_on_buy,
            'notify_on_sell': self.notify_on_sell,
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }
