import os
from flask import Flask
from dotenv import load_dotenv
from flask_login import LoginManager
from models import db, User
from models.report import Report
from models.template import ReportTemplate, TemplateField
from models.recipient import EmailRecipient
from models.audit_log import AuditLog
from models.notification import Notification
from email_service import mail
from routes.auth import auth_bp
from routes.reports import reports_bp
from routes.admin import admin_bp
from routes.api import api_bp

load_dotenv()


def create_app():
    app = Flask(__name__)

    # ─── Config ──────────────────────────────────────────────────────────────
    app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'dev-secret-key-change-me')
    app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv('DATABASE_URL', 'sqlite:///consultation.db')
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

    app.config['MAIL_SERVER'] = os.getenv('MAIL_SERVER', 'smtp.gmail.com')
    app.config['MAIL_PORT'] = int(os.getenv('MAIL_PORT', 587))
    app.config['MAIL_USE_TLS'] = os.getenv('MAIL_USE_TLS', 'True') == 'True'
    app.config['MAIL_USERNAME'] = os.getenv('MAIL_USERNAME', '')
    app.config['MAIL_PASSWORD'] = os.getenv('MAIL_PASSWORD', '')
    app.config['MAIL_DEFAULT_SENDER'] = os.getenv('MAIL_USERNAME', '')

    # ─── Extensions ──────────────────────────────────────────────────────────
    db.init_app(app)
    mail.init_app(app)

    login_manager = LoginManager()
    login_manager.init_app(app)
    login_manager.login_view = 'auth.login'
    login_manager.login_message = 'Bu sayfaya erişmek için lütfen giriş yapın.'
    login_manager.login_message_category = 'info'

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    # ─── Blueprints ───────────────────────────────────────────────────────────
    app.register_blueprint(auth_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(api_bp)

    # ─── Init DB & Seed ───────────────────────────────────────────────────────
    with app.app_context():
        db.create_all()
        _seed_defaults()

    return app


def _seed_defaults():
    """Seed admin user and default template if DB is empty."""
    # Admin user
    if not User.query.filter_by(username='admin').first():
        admin = User(
            username=os.getenv('ADMIN_USERNAME', 'admin'),
            email=os.getenv('ADMIN_EMAIL', 'admin@example.com'),
            role='admin',
        )
        admin.set_password(os.getenv('ADMIN_PASSWORD', 'admin123'))
        db.session.add(admin)

    # Default template
    if not ReportTemplate.query.first():
        template = ReportTemplate(
            name='Standard Sales Evaluation',
            description='Default template for evaluating buy/sell transactions',
            transaction_type='both',
            threshold=60.0,
            is_active=True,
            is_default=True,
        )
        db.session.add(template)
        db.session.flush()

        default_fields = [
            ('Financial Viability', 'Finance', 'Assessment of financial soundness', 2.0),
            ('Market Position', 'Market', 'Competitive standing and market share', 1.5),
            ('Legal Compliance', 'Legal', 'Regulatory and legal adherence', 2.0),
            ('Due Diligence', 'Process', 'Thoroughness of investigation', 1.5),
            ('Negotiation Terms', 'Negotiation', 'Favorability of terms', 1.0),
            ('Risk Assessment', 'Risk', 'Evaluation of potential risks', 1.5),
            ('Documentation', 'Process', 'Quality and completeness of documents', 1.0),
            ('Timeline', 'Logistics', 'Feasibility and clarity of timeline', 1.0),
        ]
        for i, (name, cat, desc, weight) in enumerate(default_fields):
            db.session.add(TemplateField(
                template_id=template.id,
                field_name=name,
                category=cat,
                description=desc,
                weight=weight,
                order_index=i,
            ))

    # Default email recipient
    if not EmailRecipient.query.first():
        db.session.add(EmailRecipient(
            name='Admin',
            email=os.getenv('DEFAULT_RECIPIENT_EMAIL', 'admin@example.com'),
            role='Yönetici',
            is_active=True,
            notify_on_buy=True,
            notify_on_sell=True,
        ))

    db.session.commit()


if __name__ == '__main__':
    app = create_app()
    app.run(debug=True, port=5000)
