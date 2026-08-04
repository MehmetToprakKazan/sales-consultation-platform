from __future__ import annotations

from typing import Any

from .database import db
from datetime import datetime


class Report(db.Model):
    __tablename__ = 'reports'

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    transaction_type = db.Column(db.String(20), nullable=False)  # 'buy' or 'sell'
    status = db.Column(db.String(20), default='pending')  # pending, approved, rejected
    total_score = db.Column(db.Float, default=0.0)
    threshold = db.Column(db.Float, default=60.0)
    email_sent = db.Column(db.Boolean, default=False)
    email_sent_at = db.Column(db.DateTime)
    submitted_by = db.Column(db.String(120))
    submitted_email = db.Column(db.String(120))
    notes = db.Column(db.Text)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    template_id = db.Column(db.Integer, db.ForeignKey('report_templates.id'), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    criteria = db.relationship('ReportCriteria', backref='report', lazy=True, cascade='all, delete-orphan')

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

    def calculate_score(self):
        if not self.criteria:
            return 0.0
        total_weight = sum(c.weight for c in self.criteria)
        if total_weight == 0:
            return 0.0
        weighted_score = sum(c.score * c.weight for c in self.criteria)
        return round((weighted_score / (total_weight * 10)) * 100, 2)

    def threshold_met(self):
        return self.total_score >= self.threshold

    def to_dict(self):
        return {
            'id': self.id,
            'title': self.title,
            'transaction_type': self.transaction_type,
            'status': self.status,
            'total_score': self.total_score,
            'threshold': self.threshold,
            'threshold_met': self.threshold_met(),
            'email_sent': self.email_sent,
            'email_sent_at': self.email_sent_at.isoformat() if self.email_sent_at else None,
            'submitted_by': self.submitted_by,
            'submitted_email': self.submitted_email,
            'notes': self.notes,
            'user_id': self.user_id,
            'template_id': self.template_id,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'criteria': [c.to_dict() for c in self.criteria],
        }


class ReportCriteria(db.Model):
    __tablename__ = 'report_criteria'

    id = db.Column(db.Integer, primary_key=True)
    report_id = db.Column(db.Integer, db.ForeignKey('reports.id'), nullable=False)
    criterion_name = db.Column(db.String(200), nullable=False)
    category = db.Column(db.String(100))
    score = db.Column(db.Float, default=0.0)   # 0-10
    weight = db.Column(db.Float, default=1.0)
    comment = db.Column(db.Text)

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

    def to_dict(self):
        return {
            'id': self.id,
            'criterion_name': self.criterion_name,
            'category': self.category,
            'score': self.score,
            'weight': self.weight,
            'comment': self.comment,
        }
