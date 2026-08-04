"""Audit logging and notification helper utilities."""
from flask import request
from flask_login import current_user
from models import db, AuditLog, Notification


def log_action(action, category='general', description='', target_type=None, target_id=None,
               user_id=None, username=None):
    """Create an audit log entry."""
    try:
        uid = user_id or (current_user.id if current_user and current_user.is_authenticated else None)
        uname = username or (current_user.username if current_user and current_user.is_authenticated else 'system')
        ip = request.remote_addr if request else None
        ua = request.headers.get('User-Agent', '')[:500] if request else None

        entry = AuditLog(
            user_id=uid,
            username=uname,
            action=action,
            category=category,
            description=description,
            target_type=target_type,
            target_id=target_id,
            ip_address=ip,
            user_agent=ua,
        )
        db.session.add(entry)
        db.session.commit()
    except Exception:
        db.session.rollback()


def create_notification(user_id, title, message='', category='info', icon='🔔',
                        action_url=None, target_type=None, target_id=None):
    """Create a notification for a specific user."""
    try:
        n = Notification(
            user_id=user_id,
            title=title,
            message=message,
            category=category,
            icon=icon,
            action_url=action_url,
            target_type=target_type,
            target_id=target_id,
        )
        db.session.add(n)
        db.session.commit()
        return n
    except Exception:
        db.session.rollback()
        return None


def notify_admins(title, message='', category='info', icon='🔔',
                  action_url=None, target_type=None, target_id=None):
    """Send a notification to all admin users."""
    from models import User
    admins = User.query.filter_by(role='admin', is_active=True).all()
    for admin in admins:
        create_notification(
            user_id=admin.id,
            title=title,
            message=message,
            category=category,
            icon=icon,
            action_url=action_url,
            target_type=target_type,
            target_id=target_id,
        )
