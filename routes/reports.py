from flask import Blueprint, render_template, request, jsonify, redirect, url_for
from flask_login import login_required, current_user
from models import db, Report, ReportCriteria, ReportTemplate, TemplateField, EmailRecipient
from datetime import datetime, timezone
from email_service import send_threshold_email
from audit_helpers import log_action, create_notification, notify_admins

reports_bp = Blueprint('reports', __name__)


@reports_bp.route('/')
def index():
    return redirect(url_for('reports.dashboard'))


@reports_bp.route('/dashboard')
@login_required
def dashboard():
    user_reports = Report.query.filter_by(user_id=current_user.id).order_by(Report.created_at.desc()).limit(10).all()
    total_reports = Report.query.filter_by(user_id=current_user.id).count()
    threshold_met = Report.query.filter_by(user_id=current_user.id, status='approved').count()
    rejected = Report.query.filter_by(user_id=current_user.id, status='rejected').count()
    draft_count = Report.query.filter_by(user_id=current_user.id, status='draft').count()
    return render_template('reports/dashboard.html',
                           reports=user_reports,
                           total_reports=total_reports,
                           threshold_met=threshold_met,
                           rejected=rejected,
                           draft_count=draft_count)


@reports_bp.route('/report/new', methods=['GET', 'POST'])
@login_required
def new_report():
    templates = ReportTemplate.query.filter_by(is_active=True).all()
    if request.method == 'GET':
        return render_template('reports/new_report.html', templates=templates)

    data = request.get_json()
    template_id = data.get('template_id')
    title = data.get('title')
    transaction_type = data.get('transaction_type')
    submitted_by = data.get('submitted_by', current_user.username)
    submitted_email = data.get('submitted_email', current_user.email)
    notes = data.get('notes', '')
    criteria_data = data.get('criteria', [])
    is_draft = data.get('is_draft', False)

    # Template is required — criteria are defined by the template
    if not template_id:
        return jsonify({'success': False, 'message': 'Bir şablon seçmelisiniz'}), 400

    template = db.session.get(ReportTemplate, template_id)
    if not template:
        return jsonify({'success': False, 'message': 'Şablon bulunamadı'}), 404

    threshold = template.threshold

    # Build a lookup from submitted criteria (keyed by name) for met/comment
    submitted_map = {}
    for c in criteria_data:
        submitted_map[c.get('name', '')] = {
            'met': c.get('met', False),
            'comment': c.get('comment', ''),
        }

    report = Report(
        title=title,
        transaction_type=transaction_type,
        submitted_by=submitted_by,
        submitted_email=submitted_email,
        notes=notes,
        user_id=current_user.id,
        template_id=template_id,
        threshold=threshold,
        status='draft' if is_draft else 'pending',
    )
    db.session.add(report)
    db.session.flush()

    # Use template fields as the authoritative criteria list
    template_fields = TemplateField.query.filter_by(
        template_id=template.id
    ).order_by(TemplateField.order_index).all()

    for field in template_fields:
        user_input = submitted_map.get(field.field_name, {})
        is_met = bool(user_input.get('met', False))
        criterion = ReportCriteria(
            report_id=report.id,
            criterion_name=field.field_name,
            category=field.category or '',
            score=10.0 if is_met else 0.0,
            weight=field.weight,
            comment=user_input.get('comment', ''),
        )
        db.session.add(criterion)

    db.session.flush()
    report.total_score = report.calculate_score()

    if is_draft:
        report.status = 'draft'
        db.session.commit()
        log_action('save_draft', 'report', f'Saved draft report: {title}',
                   target_type='report', target_id=report.id)
        return jsonify({
            'success': True,
            'report_id': report.id,
            'total_score': report.total_score,
            'is_draft': True,
        })

    if report.threshold_met():
        report.status = 'approved'
    else:
        report.status = 'rejected'

    # Send email notification for both approved and rejected reports
    recipients = EmailRecipient.query.filter_by(is_active=True).all()
    if transaction_type == 'buy':
        recipients = [r for r in recipients if r.notify_on_buy]
    else:
        recipients = [r for r in recipients if r.notify_on_sell]

    if recipients:
        success = send_threshold_email(report, [r.email for r in recipients])
        if success:
            report.email_sent = True
            report.email_sent_at = datetime.now(timezone.utc)

    db.session.commit()

    # Audit & Notifications
    log_action('create_report', 'report', f'Created report: {title} (Score: {report.total_score}%)',
               target_type='report', target_id=report.id)

    status_icon = '✅' if report.threshold_met() else '❌'
    status_text = 'Onaylandı' if report.threshold_met() else 'Reddedildi'
    notify_admins(
        title=f'{status_icon} Yeni Rapor: {report.title}',
        message=f'{current_user.username} tarafından oluşturuldu. Puan: {report.total_score}% — {status_text}',
        category='success' if report.threshold_met() else 'warning',
        icon=status_icon,
        action_url=f'/report/{report.id}',
        target_type='report',
        target_id=report.id,
    )

    # Risk alert
    if report.total_score < 30:
        notify_admins(
            title=f'⚠️ Yüksek Risk Raporu Tespit Edildi',
            message=f'"{report.title}" raporu çok düşük puan aldı: {report.total_score}%',
            category='danger',
            icon='🚨',
            action_url=f'/report/{report.id}',
            target_type='report',
            target_id=report.id,
        )

    return jsonify({
        'success': True,
        'report_id': report.id,
        'total_score': report.total_score,
        'threshold_met': report.threshold_met(),
        'email_sent': report.email_sent,
    })


@reports_bp.route('/report/<int:report_id>')
@login_required
def view_report(report_id):
    report = Report.query.get_or_404(report_id)
    if report.user_id != current_user.id and not current_user.is_admin():
        return jsonify({'error': 'Unauthorized'}), 403
    return render_template('reports/view_report.html', report=report)


@reports_bp.route('/reports')
@login_required
def list_reports():
    page = request.args.get('page', 1, type=int)
    status = request.args.get('status', '')
    tx_type = request.args.get('type', '')

    query = Report.query.filter_by(user_id=current_user.id)
    if status:
        query = query.filter_by(status=status)
    if tx_type:
        query = query.filter_by(transaction_type=tx_type)

    reports = query.order_by(Report.created_at.desc()).paginate(page=page, per_page=10)
    return render_template('reports/list_reports.html', reports=reports,
                           status_filter=status, type_filter=tx_type)
