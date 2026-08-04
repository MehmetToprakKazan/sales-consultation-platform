import os
import re
import random
import string
from flask import Blueprint, render_template, request, jsonify, redirect, url_for, flash, current_app, session
from flask_login import login_required, current_user
from functools import wraps
from models import db, User, Report, ReportTemplate, TemplateField, EmailRecipient, AuditLog, Notification
from email_service import send_threshold_email, send_verification_email, mail
from flask_mail import Message
from audit_helpers import log_action, create_notification
from datetime import datetime, timedelta

admin_bp = Blueprint('admin', __name__, url_prefix='/admin')


def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_admin():
            return jsonify({'error': 'Admin access required'}), 403
        return f(*args, **kwargs)
    return decorated_function


@admin_bp.route('/dashboard')
@login_required
@admin_required
def dashboard():
    stats = {
        'total_reports': Report.query.count(),
        'approved_reports': Report.query.filter_by(status='approved').count(),
        'rejected_reports': Report.query.filter_by(status='rejected').count(),
        'pending_reports': Report.query.filter_by(status='pending').count(),
        'draft_reports': Report.query.filter_by(status='draft').count(),
        'total_users': User.query.count(),
        'active_users': User.query.filter_by(is_active=True).count(),
        'emails_sent': Report.query.filter_by(email_sent=True).count(),
        'buy_reports': Report.query.filter_by(transaction_type='buy').count(),
        'sell_reports': Report.query.filter_by(transaction_type='sell').count(),
        'templates_count': ReportTemplate.query.filter_by(is_active=True).count(),
    }
    recent_reports = Report.query.order_by(Report.created_at.desc()).limit(10).all()
    recent_logs = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(8).all()
    return render_template('admin/dashboard.html', stats=stats,
                           recent_reports=recent_reports, recent_logs=recent_logs)


@admin_bp.route('/control-panel')
@login_required
@admin_required
def control_panel():
    return render_template('admin/control_panel.html')


# ─── Users ───────────────────────────────────────────────────────────────────

@admin_bp.route('/users')
@login_required
@admin_required
def users():
    all_users = User.query.order_by(User.created_at.desc()).all()
    return render_template('admin/users.html', users=all_users)


@admin_bp.route('/users/<int:user_id>/toggle', methods=['POST'])
@login_required
@admin_required
def toggle_user(user_id):
    user = User.query.get_or_404(user_id)
    user.is_active = not user.is_active
    db.session.commit()
    action = 'activate_user' if user.is_active else 'deactivate_user'
    log_action(action, 'admin', f'{"Activated" if user.is_active else "Deactivated"} user: {user.username}',
               target_type='user', target_id=user.id)
    return jsonify({'success': True, 'is_active': user.is_active})


@admin_bp.route('/users/<int:user_id>/role', methods=['POST'])
@login_required
@admin_required
def change_role(user_id):
    user = User.query.get_or_404(user_id)
    data = request.get_json()
    old_role = user.role
    user.role = data.get('role', 'user')
    db.session.commit()
    log_action('change_role', 'admin', f'Changed role of {user.username}: {old_role} → {user.role}',
               target_type='user', target_id=user.id)
    return jsonify({'success': True, 'role': user.role})


@admin_bp.route('/users/create', methods=['POST'])
@login_required
@admin_required
def create_user():
    data = request.get_json()
    if User.query.filter_by(username=data['username']).first():
        return jsonify({'success': False, 'message': 'Username taken'}), 400
    user = User(username=data['username'], email=data['email'], role=data.get('role', 'user'))
    user.set_password(data['password'])
    db.session.add(user)
    db.session.commit()
    log_action('create_user', 'admin', f'Created user: {user.username} ({user.role})',
               target_type='user', target_id=user.id)
    return jsonify({'success': True, 'user': user.to_dict()})


@admin_bp.route('/users/<int:user_id>', methods=['DELETE'])
@login_required
@admin_required
def delete_user(user_id):
    user = User.query.get_or_404(user_id)
    if user.id == current_user.id:
        return jsonify({'success': False, 'message': 'Cannot delete yourself'}), 400
    username = user.username
    db.session.delete(user)
    db.session.commit()
    log_action('delete_user', 'admin', f'Deleted user: {username}',
               target_type='user', target_id=user_id)
    return jsonify({'success': True})


# ─── Templates ───────────────────────────────────────────────────────────────

@admin_bp.route('/templates')
@login_required
@admin_required
def templates():
    all_templates = ReportTemplate.query.order_by(ReportTemplate.created_at.desc()).all()
    return render_template('admin/templates.html', templates=all_templates)


@admin_bp.route('/templates/create', methods=['POST'])
@login_required
@admin_required
def create_template():
    data = request.get_json()
    template = ReportTemplate(
        name=data['name'],
        description=data.get('description', ''),
        transaction_type=data.get('transaction_type', 'both'),
        threshold=float(data.get('threshold', 60)),
        is_active=True,
        is_default=data.get('is_default', False),
    )
    db.session.add(template)
    db.session.flush()

    for i, field in enumerate(data.get('fields', [])):
        tf = TemplateField(
            template_id=template.id,
            field_name=field['name'],
            category=field.get('category', ''),
            description=field.get('description', ''),
            weight=float(field.get('weight', 1)),
            order_index=i,
        )
        db.session.add(tf)

    if data.get('is_default'):
        ReportTemplate.query.filter(ReportTemplate.id != template.id).update({'is_default': False})

    db.session.commit()
    log_action('create_template', 'admin', f'Created template: {template.name}',
               target_type='template', target_id=template.id)
    return jsonify({'success': True, 'template': template.to_dict()})


@admin_bp.route('/templates/<int:template_id>', methods=['PUT'])
@login_required
@admin_required
def update_template(template_id):
    template = ReportTemplate.query.get_or_404(template_id)
    data = request.get_json()
    template.name = data.get('name', template.name)
    template.description = data.get('description', template.description)
    template.transaction_type = data.get('transaction_type', template.transaction_type)
    template.threshold = float(data.get('threshold', template.threshold))
    template.is_active = data.get('is_active', template.is_active)
    template.is_default = data.get('is_default', template.is_default)

    if data.get('is_default'):
        ReportTemplate.query.filter(ReportTemplate.id != template_id).update({'is_default': False})

    # Replace fields if provided
    if 'fields' in data:
        TemplateField.query.filter_by(template_id=template_id).delete()
        for i, field in enumerate(data['fields']):
            tf = TemplateField(
                template_id=template.id,
                field_name=field['name'],
                category=field.get('category', ''),
                description=field.get('description', ''),
                weight=float(field.get('weight', 1)),
                order_index=i,
            )
            db.session.add(tf)

    db.session.commit()
    log_action('update_template', 'admin', f'Updated template: {template.name}',
               target_type='template', target_id=template.id)
    return jsonify({'success': True, 'template': template.to_dict()})


@admin_bp.route('/templates/<int:template_id>', methods=['DELETE'])
@login_required
@admin_required
def delete_template(template_id):
    template = ReportTemplate.query.get_or_404(template_id)
    name = template.name
    db.session.delete(template)
    db.session.commit()
    log_action('delete_template', 'admin', f'Deleted template: {name}',
               target_type='template', target_id=template_id)
    return jsonify({'success': True})


# ─── Recipients ──────────────────────────────────────────────────────────────

@admin_bp.route('/recipients')
@login_required
@admin_required
def recipients():
    all_recipients = EmailRecipient.query.order_by(EmailRecipient.created_at.desc()).all()
    return render_template('admin/recipients.html', recipients=all_recipients)


@admin_bp.route('/recipients/create', methods=['POST'])
@login_required
@admin_required
def create_recipient():
    data = request.get_json()
    if EmailRecipient.query.filter_by(email=data['email']).first():
        return jsonify({'success': False, 'message': 'Email already exists'}), 400
    r = EmailRecipient(
        name=data['name'],
        email=data['email'],
        role=data.get('role', ''),
        notify_on_buy=data.get('notify_on_buy', True),
        notify_on_sell=data.get('notify_on_sell', True),
    )
    db.session.add(r)
    db.session.commit()
    log_action('create_recipient', 'admin', f'Added email recipient: {r.email}')
    return jsonify({'success': True, 'recipient': r.to_dict()})


@admin_bp.route('/recipients/<int:recipient_id>', methods=['PUT'])
@login_required
@admin_required
def update_recipient(recipient_id):
    r = EmailRecipient.query.get_or_404(recipient_id)
    data = request.get_json()
    r.name = data.get('name', r.name)
    r.email = data.get('email', r.email)
    r.role = data.get('role', r.role)
    r.is_active = data.get('is_active', r.is_active)
    r.notify_on_buy = data.get('notify_on_buy', r.notify_on_buy)
    r.notify_on_sell = data.get('notify_on_sell', r.notify_on_sell)
    db.session.commit()
    return jsonify({'success': True, 'recipient': r.to_dict()})


@admin_bp.route('/recipients/<int:recipient_id>', methods=['DELETE'])
@login_required
@admin_required
def delete_recipient(recipient_id):
    r = EmailRecipient.query.get_or_404(recipient_id)
    db.session.delete(r)
    db.session.commit()
    log_action('delete_recipient', 'admin', f'Removed email recipient: {r.email}')
    return jsonify({'success': True})


# ─── All Reports ─────────────────────────────────────────────────────────────

@admin_bp.route('/reports')
@login_required
@admin_required
def all_reports():
    page = request.args.get('page', 1, type=int)
    status_filter = request.args.get('status', '')
    type_filter = request.args.get('type', '')

    query = Report.query
    if status_filter:
        query = query.filter_by(status=status_filter)
    if type_filter:
        query = query.filter_by(transaction_type=type_filter)

    reports = query.order_by(Report.created_at.desc()).paginate(page=page, per_page=15)
    return render_template('admin/reports.html', reports=reports,
                           status_filter=status_filter, type_filter=type_filter)


@admin_bp.route('/reports/<int:report_id>/resend-email', methods=['POST'])
@login_required
@admin_required
def resend_email(report_id):
    report = Report.query.get_or_404(report_id)
    recipients = EmailRecipient.query.filter_by(is_active=True).all()
    emails = [r.email for r in recipients]
    if not emails:
        return jsonify({'success': False, 'message': 'No active recipients'}), 400
    success = send_threshold_email(report, emails)
    if success:
        report.email_sent = True
        report.email_sent_at = datetime.utcnow()
        db.session.commit()
        log_action('resend_email', 'admin', f'Resent email for report #{report.id}',
                   target_type='report', target_id=report.id)
    return jsonify({'success': success})


@admin_bp.route('/reports/<int:report_id>', methods=['DELETE'])
@login_required
@admin_required
def delete_report(report_id):
    report = Report.query.get_or_404(report_id)
    title = report.title
    db.session.delete(report)
    db.session.commit()
    log_action('delete_report', 'admin', f'Deleted report: {title}',
               target_type='report', target_id=report_id)
    return jsonify({'success': True})


# ─── Audit Logs ──────────────────────────────────────────────────────────────

@admin_bp.route('/audit-logs')
@login_required
@admin_required
def audit_logs():
    page = request.args.get('page', 1, type=int)
    category = request.args.get('category', '')
    query = AuditLog.query
    if category:
        query = query.filter_by(category=category)
    logs = query.order_by(AuditLog.created_at.desc()).paginate(page=page, per_page=25)
    return render_template('admin/audit_logs.html', logs=logs, category_filter=category)


# ─── Email Settings (.env) ───────────────────────────────────────────────────

def _env_path():
    """Return the absolute path to the .env file."""
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '.env')


def _read_env():
    """Read .env file and return contents as a dict."""
    env = {}
    path = _env_path()
    if os.path.exists(path):
        with open(path, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith('#'):
                    continue
                if '=' in line:
                    key, _, value = line.partition('=')
                    env[key.strip()] = value.strip()
    return env


def _write_env_key(key, value):
    """Update a single key in the .env file, preserving comments and order."""
    path = _env_path()
    lines = []
    found = False
    if os.path.exists(path):
        with open(path, 'r', encoding='utf-8') as f:
            lines = f.readlines()
    new_lines = []
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith('#') and '=' in stripped:
            k, _, _ = stripped.partition('=')
            if k.strip() == key:
                new_lines.append(f'{key}={value}\n')
                found = True
                continue
        new_lines.append(line)
    if not found:
        new_lines.append(f'{key}={value}\n')
    with open(path, 'w', encoding='utf-8') as f:
        f.writelines(new_lines)


@admin_bp.route('/email-settings')
@login_required
@admin_required
def email_settings():
    env = _read_env()
    settings = {
        'mail_server': env.get('MAIL_SERVER', 'smtp.gmail.com'),
        'mail_port': env.get('MAIL_PORT', '587'),
        'mail_use_tls': env.get('MAIL_USE_TLS', 'True'),
        'mail_username': env.get('MAIL_USERNAME', ''),
        'mail_password': env.get('MAIL_PASSWORD', ''),
    }
    return render_template('admin/email_settings.html', settings=settings)


@admin_bp.route('/email-settings', methods=['POST'])
@login_required
@admin_required
def save_email_settings():
    data = request.get_json()
    keys_map = {
        'mail_server': 'MAIL_SERVER',
        'mail_port': 'MAIL_PORT',
        'mail_use_tls': 'MAIL_USE_TLS',
        'mail_username': 'MAIL_USERNAME',
        'mail_password': 'MAIL_PASSWORD',
    }
    for form_key, env_key in keys_map.items():
        if form_key in data:
            _write_env_key(env_key, data[form_key])

    # Hot-reload Flask mail config
    current_app.config['MAIL_SERVER'] = data.get('mail_server', current_app.config['MAIL_SERVER'])
    current_app.config['MAIL_PORT'] = int(data.get('mail_port', current_app.config['MAIL_PORT']))
    current_app.config['MAIL_USE_TLS'] = data.get('mail_use_tls', 'True') == 'True'
    current_app.config['MAIL_USERNAME'] = data.get('mail_username', current_app.config['MAIL_USERNAME'])
    current_app.config['MAIL_PASSWORD'] = data.get('mail_password', current_app.config['MAIL_PASSWORD'])
    current_app.config['MAIL_DEFAULT_SENDER'] = data.get('mail_username', current_app.config['MAIL_USERNAME'])

    # Re-init mail with new config
    mail.init_app(current_app)
    log_action('update_email_settings', 'admin', 'Updated email SMTP settings')

    return jsonify({'success': True, 'message': 'E-posta ayarları kaydedildi.'})


@admin_bp.route('/email-settings/test', methods=['POST'])
@login_required
@admin_required
def test_email():
    """Send a test email to verify SMTP settings."""
    data = request.get_json()
    test_to = data.get('test_email', current_app.config.get('MAIL_USERNAME', ''))
    if not test_to:
        return jsonify({'success': False, 'message': 'Geçerli bir test e-posta adresi girin.'}), 400
    try:
        msg = Message(
            subject='[SalesPro] ✅ Test E-postası',
            recipients=[test_to],
            html='<h2 style="font-family:Inter,sans-serif;color:#22c583">✅ E-posta bağlantısı başarılı!</h2>'
                 '<p style="font-family:Inter,sans-serif;color:#eee">Bu mesaj SalesPro platformu tarafından gönderilmiştir.</p>',
            sender=current_app.config.get('MAIL_DEFAULT_SENDER'),
        )
        mail.send(msg)
        return jsonify({'success': True, 'message': f'Test e-postası {test_to} adresine gönderildi.'})
    except Exception as e:
        return jsonify({'success': False, 'message': f'Hata: {str(e)}'}), 500


# ─── User Settings (Profile Change with Email Verification) ─────────────────

def _generate_code():
    """Generate a 6-digit verification code."""
    return ''.join(random.choices(string.digits, k=6))


@admin_bp.route('/user-settings')
@login_required
def user_settings():
    """User settings page — accessible by any authenticated user."""
    return render_template('admin/user_settings.html')


@admin_bp.route('/user-settings/send-code', methods=['POST'])
@login_required
def send_settings_code():
    """Send a verification code to the user's email for profile changes."""
    data = request.get_json()
    change_type = data.get('change_type')  # 'username' or 'password'

    if change_type not in ('username', 'password'):
        return jsonify({'success': False, 'message': 'Geçersiz işlem türü'}), 400

    # For username change, validate new username
    if change_type == 'username':
        new_username = data.get('new_username', '').strip()
        if not new_username or len(new_username) < 3:
            return jsonify({'success': False, 'message': 'Kullanıcı adı en az 3 karakter olmalıdır'}), 400
        if User.query.filter_by(username=new_username).first():
            return jsonify({'success': False, 'message': 'Bu kullanıcı adı zaten kullanılıyor'}), 400

    # For password change, validate current password
    if change_type == 'password':
        current_password = data.get('current_password', '')
        if not current_user.check_password(current_password):
            return jsonify({'success': False, 'message': 'Mevcut şifre yanlış'}), 400
        new_password = data.get('new_password', '')
        if len(new_password) < 6:
            return jsonify({'success': False, 'message': 'Yeni şifre en az 6 karakter olmalıdır'}), 400

    code = _generate_code()

    # Store the change request in session
    purpose_text = 'Kullanıcı Adı Değişikliği' if change_type == 'username' else 'Şifre Değişikliği'
    session['settings_change'] = {
        'change_type': change_type,
        'code': code,
        'user_id': current_user.id,
        'expires': (datetime.utcnow() + timedelta(minutes=10)).isoformat(),
    }
    if change_type == 'username':
        session['settings_change']['new_username'] = data.get('new_username', '').strip()
    elif change_type == 'password':
        session['settings_change']['new_password'] = data.get('new_password', '')

    success = send_verification_email(
        current_user.email, code, current_user.username, purpose=purpose_text
    )

    if success:
        return jsonify({
            'success': True,
            'message': f'Doğrulama kodu {current_user.email} adresine gönderildi'
        })
    return jsonify({'success': False, 'message': 'Doğrulama e-postası gönderilemedi'}), 500


@admin_bp.route('/user-settings/verify', methods=['POST'])
@login_required
def verify_settings_change():
    """Verify code and apply the profile change."""
    data = request.get_json()
    code = data.get('code', '').strip()

    change_data = session.get('settings_change')
    if not change_data:
        return jsonify({'success': False, 'message': 'Değişiklik oturumu bulunamadı. Lütfen tekrar deneyin.'}), 400

    # Verify user match
    if change_data['user_id'] != current_user.id:
        session.pop('settings_change', None)
        return jsonify({'success': False, 'message': 'Oturum uyuşmazlığı'}), 400

    # Check expiry
    expires = datetime.fromisoformat(change_data['expires'])
    if datetime.utcnow() > expires:
        session.pop('settings_change', None)
        return jsonify({'success': False, 'message': 'Doğrulama kodu süresi doldu. Lütfen tekrar deneyin.'}), 400

    if code != change_data['code']:
        return jsonify({'success': False, 'message': 'Geçersiz doğrulama kodu'}), 400

    change_type = change_data['change_type']

    if change_type == 'username':
        new_username = change_data['new_username']
        if User.query.filter_by(username=new_username).first():
            session.pop('settings_change', None)
            return jsonify({'success': False, 'message': 'Bu kullanıcı adı zaten kullanılıyor'}), 400
        old_username = current_user.username
        current_user.username = new_username
        db.session.commit()
        session.pop('settings_change', None)
        log_action('change_username', 'profile', f'Username changed: {old_username} → {new_username}',
                   target_type='user', target_id=current_user.id)
        return jsonify({
            'success': True,
            'message': f'Kullanıcı adı başarıyla "{new_username}" olarak değiştirildi',
            'new_value': new_username,
        })

    elif change_type == 'password':
        current_user.set_password(change_data['new_password'])
        db.session.commit()
        session.pop('settings_change', None)
        log_action('change_password', 'profile', f'Password changed for user: {current_user.username}',
                   target_type='user', target_id=current_user.id)
        return jsonify({
            'success': True,
            'message': 'Şifre başarıyla değiştirildi',
        })

    session.pop('settings_change', None)
    return jsonify({'success': False, 'message': 'Bilinmeyen işlem türü'}), 400


@admin_bp.route('/user-settings/resend-code', methods=['POST'])
@login_required
def resend_settings_code():
    """Resend the verification code for profile changes."""
    change_data = session.get('settings_change')
    if not change_data or change_data['user_id'] != current_user.id:
        return jsonify({'success': False, 'message': 'Değişiklik oturumu bulunamadı'}), 400

    code = _generate_code()
    change_data['code'] = code
    change_data['expires'] = (datetime.utcnow() + timedelta(minutes=10)).isoformat()
    session['settings_change'] = change_data

    purpose_text = 'Kullanıcı Adı Değişikliği' if change_data['change_type'] == 'username' else 'Şifre Değişikliği'
    success = send_verification_email(
        current_user.email, code, current_user.username, purpose=purpose_text
    )
    if success:
        return jsonify({'success': True, 'message': 'Yeni doğrulama kodu gönderildi'})
    return jsonify({'success': False, 'message': 'E-posta gönderilemedi'}), 500


# ─── Admin-Managed User Settings (Change Any User's Credentials) ────────────

@admin_bp.route('/manage-user/<int:user_id>/send-code', methods=['POST'])
@login_required
@admin_required
def admin_send_user_code(user_id):
    """Admin: Send verification code to a user's email for credential changes."""
    user = User.query.get_or_404(user_id)
    data = request.get_json()
    change_type = data.get('change_type')  # 'username' or 'password'

    if change_type not in ('username', 'password'):
        return jsonify({'success': False, 'message': 'Geçersiz işlem türü'}), 400

    if change_type == 'username':
        new_username = data.get('new_username', '').strip()
        if not new_username or len(new_username) < 3:
            return jsonify({'success': False, 'message': 'Kullanıcı adı en az 3 karakter olmalıdır'}), 400
        existing = User.query.filter_by(username=new_username).first()
        if existing and existing.id != user.id:
            return jsonify({'success': False, 'message': 'Bu kullanıcı adı zaten kullanılıyor'}), 400

    if change_type == 'password':
        new_password = data.get('new_password', '')
        if len(new_password) < 6:
            return jsonify({'success': False, 'message': 'Yeni şifre en az 6 karakter olmalıdır'}), 400

    code = _generate_code()
    purpose_text = 'Kullanıcı Adı Değişikliği (Yönetici)' if change_type == 'username' else 'Şifre Değişikliği (Yönetici)'

    session_key = f'admin_user_change_{user_id}'
    session[session_key] = {
        'change_type': change_type,
        'code': code,
        'target_user_id': user.id,
        'admin_id': current_user.id,
        'expires': (datetime.utcnow() + timedelta(minutes=10)).isoformat(),
    }
    if change_type == 'username':
        session[session_key]['new_username'] = data.get('new_username', '').strip()
    elif change_type == 'password':
        session[session_key]['new_password'] = data.get('new_password', '')

    success = send_verification_email(
        user.email, code, user.username, purpose=purpose_text
    )

    if success:
        return jsonify({
            'success': True,
            'message': f'Doğrulama kodu {user.email} adresine gönderildi'
        })
    return jsonify({'success': False, 'message': 'Doğrulama e-postası gönderilemedi'}), 500


@admin_bp.route('/manage-user/<int:user_id>/verify', methods=['POST'])
@login_required
@admin_required
def admin_verify_user_change(user_id):
    """Admin: Verify code and apply credential change for a user."""
    user = User.query.get_or_404(user_id)
    data = request.get_json()
    code = data.get('code', '').strip()

    session_key = f'admin_user_change_{user_id}'
    change_data = session.get(session_key)
    if not change_data:
        return jsonify({'success': False, 'message': 'Değişiklik oturumu bulunamadı. Lütfen tekrar deneyin.'}), 400

    if change_data['admin_id'] != current_user.id:
        session.pop(session_key, None)
        return jsonify({'success': False, 'message': 'Oturum uyuşmazlığı'}), 400

    expires = datetime.fromisoformat(change_data['expires'])
    if datetime.utcnow() > expires:
        session.pop(session_key, None)
        return jsonify({'success': False, 'message': 'Doğrulama kodu süresi doldu. Lütfen tekrar deneyin.'}), 400

    if code != change_data['code']:
        return jsonify({'success': False, 'message': 'Geçersiz doğrulama kodu'}), 400

    change_type = change_data['change_type']

    if change_type == 'username':
        new_username = change_data['new_username']
        existing = User.query.filter_by(username=new_username).first()
        if existing and existing.id != user.id:
            session.pop(session_key, None)
            return jsonify({'success': False, 'message': 'Bu kullanıcı adı zaten kullanılıyor'}), 400
        old_username = user.username
        user.username = new_username
        db.session.commit()
        session.pop(session_key, None)
        log_action('admin_change_username', 'admin',
                   f'Admin changed username: {old_username} → {new_username} (user #{user.id})',
                   target_type='user', target_id=user.id)
        return jsonify({
            'success': True,
            'message': f'Kullanıcı adı başarıyla "{new_username}" olarak değiştirildi',
            'new_value': new_username,
        })

    elif change_type == 'password':
        user.set_password(change_data['new_password'])
        db.session.commit()
        session.pop(session_key, None)
        log_action('admin_change_password', 'admin',
                   f'Admin changed password for user: {user.username} (#{user.id})',
                   target_type='user', target_id=user.id)
        return jsonify({
            'success': True,
            'message': f'{user.username} kullanıcısının şifresi başarıyla değiştirildi',
        })

    session.pop(session_key, None)
    return jsonify({'success': False, 'message': 'Bilinmeyen işlem türü'}), 400


@admin_bp.route('/manage-user/<int:user_id>/resend-code', methods=['POST'])
@login_required
@admin_required
def admin_resend_user_code(user_id):
    """Admin: Resend verification code for a user's credential change."""
    user = User.query.get_or_404(user_id)
    session_key = f'admin_user_change_{user_id}'
    change_data = session.get(session_key)

    if not change_data or change_data['admin_id'] != current_user.id:
        return jsonify({'success': False, 'message': 'Değişiklik oturumu bulunamadı'}), 400

    code = _generate_code()
    change_data['code'] = code
    change_data['expires'] = (datetime.utcnow() + timedelta(minutes=10)).isoformat()
    session[session_key] = change_data

    purpose_text = 'Kullanıcı Adı Değişikliği (Yönetici)' if change_data['change_type'] == 'username' else 'Şifre Değişikliği (Yönetici)'
    success = send_verification_email(
        user.email, code, user.username, purpose=purpose_text
    )
    if success:
        return jsonify({'success': True, 'message': 'Yeni doğrulama kodu gönderildi'})
    return jsonify({'success': False, 'message': 'E-posta gönderilemedi'}), 500


