from .database import db
from datetime import datetime
import json


class ReportTemplate(db.Model):
    __tablename__ = 'report_templates'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    transaction_type = db.Column(db.String(20))  # 'buy', 'sell', 'both'
    threshold = db.Column(db.Float, default=60.0)
    is_active = db.Column(db.Boolean, default=True)
    is_default = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    fields = db.relationship('TemplateField', backref='template', lazy=True, cascade='all, delete-orphan')
    reports = db.relationship('Report', backref='template', lazy=True)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'description': self.description,
            'transaction_type': self.transaction_type,
            'threshold': self.threshold,
            'is_active': self.is_active,
            'is_default': self.is_default,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'fields': [f.to_dict() for f in self.fields],
        }


class TemplateField(db.Model):
    __tablename__ = 'template_fields'

    id = db.Column(db.Integer, primary_key=True)
    template_id = db.Column(db.Integer, db.ForeignKey('report_templates.id'), nullable=False)
    field_name = db.Column(db.String(200), nullable=False)
    category = db.Column(db.String(100))
    description = db.Column(db.Text)
    weight = db.Column(db.Float, default=1.0)
    order_index = db.Column(db.Integer, default=0)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

    def to_dict(self):
        return {
            'id': self.id,
            'field_name': self.field_name,
            'category': self.category,
            'description': self.description,
            'weight': self.weight,
            'order_index': self.order_index,
        }
