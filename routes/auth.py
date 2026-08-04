import random
import string
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, session
from flask_login import login_user, logout_user, login_required, current_user
from models import db, User
from datetime import datetime, timedelta
from audit_helpers import log_action
from email_service import send_verification_email

auth_bp = Blueprint('auth', __name__)


def _generate_code():
    """Generate a 6-digit verification code."""
    return ''.join(random.choices(string.digits, k=6))


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('reports.dashboard'))

    if request.method == 'POST':
        data = request.get_json() if request.is_json else request.form
        username = data.get('username')
        password = data.get('password')

        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password) and user.is_active:
            user.last_login = datetime.utcnow()
            db.session.commit()
            login_user(user, remember=True)
            log_action('login', 'auth', f'User logged in: {user.username}',
                       target_type='user', target_id=user.id)
            if request.is_json:
                return jsonify({'success': True, 'redirect': url_for('admin.dashboard') if user.is_admin() else url_for('reports.dashboard')})
            next_page = request.args.get('next')
            return redirect(next_page or (url_for('admin.dashboard') if user.is_admin() else url_for('reports.dashboard')))

        # Failed login attempt
        log_action('login_failed', 'auth', f'Failed login attempt for username: {username}',
                   username=username or 'unknown')
        if request.is_json:
            return jsonify({'success': False, 'message': 'Invalid credentials'}), 401
        flash('Invalid username or password.', 'error')

    return render_template('auth/login.html')


@auth_bp.route('/logout')
@login_required
def logout():
    log_action('logout', 'auth', f'User logged out: {current_user.username}',
               target_type='user', target_id=current_user.id)
    logout_user()
    return redirect(url_for('auth.login'))


@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        data = request.get_json() if request.is_json else request.form
        username = data.get('username')
        email = data.get('email')
        password = data.get('password')

        if User.query.filter_by(username=username).first():
            if request.is_json:
                return jsonify({'success': False, 'message': 'Bu kullanıcı adı zaten alınmış'}), 400
            flash('Username already taken.', 'error')
            return render_template('auth/register.html')

        if User.query.filter_by(email=email).first():
            if request.is_json:
                return jsonify({'success': False, 'message': 'Bu e-posta zaten kayıtlı'}), 400
            flash('Email already registered.', 'error')
            return render_template('auth/register.html')

        # Generate verification code and store registration data in session
        code = _generate_code()
        session['reg_data'] = {
            'username': username,
            'email': email,
            'password': password,
            'code': code,
            'expires': (datetime.utcnow() + timedelta(minutes=10)).isoformat(),
        }

        # Send verification email
        success = send_verification_email(email, code, username)
        if success:
            if request.is_json:
                return jsonify({
                    'success': True,
                    'needs_verification': True,
                    'message': f'Doğrulama kodu {email} adresine gönderildi'
                })
        else:
            if request.is_json:
                return jsonify({'success': False, 'message': 'Doğrulama e-postası gönderilemedi. Lütfen geçerli bir e-posta adresi girin.'}), 500

    return render_template('auth/register.html')


@auth_bp.route('/register/verify', methods=['POST'])
def verify_registration():
    """Verify the registration code and create the user account."""
    data = request.get_json()
    code = data.get('code', '').strip()

    reg_data = session.get('reg_data')
    if not reg_data:
        return jsonify({'success': False, 'message': 'Kayıt oturumu süresi doldu. Lütfen tekrar kayıt olun.'}), 400

    # Check expiry
    expires = datetime.fromisoformat(reg_data['expires'])
    if datetime.utcnow() > expires:
        session.pop('reg_data', None)
        return jsonify({'success': False, 'message': 'Doğrulama kodu süresi doldu. Lütfen tekrar kayıt olun.'}), 400

    if code != reg_data['code']:
        return jsonify({'success': False, 'message': 'Geçersiz doğrulama kodu'}), 400

    # Double-check uniqueness
    if User.query.filter_by(username=reg_data['username']).first():
        session.pop('reg_data', None)
        return jsonify({'success': False, 'message': 'Bu kullanıcı adı zaten alınmış'}), 400
    if User.query.filter_by(email=reg_data['email']).first():
        session.pop('reg_data', None)
        return jsonify({'success': False, 'message': 'Bu e-posta zaten kayıtlı'}), 400

    # Create user
    user = User(username=reg_data['username'], email=reg_data['email'], email_verified=True)
    user.set_password(reg_data['password'])
    db.session.add(user)
    db.session.commit()

    session.pop('reg_data', None)

    log_action('register', 'auth', f'New user registered (email verified): {user.username}',
               target_type='user', target_id=user.id,
               user_id=user.id, username=user.username)

    return jsonify({'success': True, 'message': 'Hesap başarıyla oluşturuldu! Giriş yapabilirsiniz.'})


@auth_bp.route('/register/resend', methods=['POST'])
def resend_registration_code():
    """Resend the registration verification code."""
    reg_data = session.get('reg_data')
    if not reg_data:
        return jsonify({'success': False, 'message': 'Kayıt oturumu bulunamadı'}), 400

    code = _generate_code()
    reg_data['code'] = code
    reg_data['expires'] = (datetime.utcnow() + timedelta(minutes=10)).isoformat()
    session['reg_data'] = reg_data

    success = send_verification_email(reg_data['email'], code, reg_data['username'])
    if success:
        return jsonify({'success': True, 'message': 'Yeni doğrulama kodu gönderildi'})
    return jsonify({'success': False, 'message': 'E-posta gönderilemedi'}), 500
