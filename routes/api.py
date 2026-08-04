import csv
import io
import json
from datetime import datetime, timedelta, timezone

from flask import Blueprint, jsonify, request, Response, make_response
from flask_login import login_required, current_user
from models import db, Report, ReportCriteria, ReportTemplate, User, AuditLog, Notification
from sqlalchemy import func, or_, desc

api_bp = Blueprint('api', __name__, url_prefix='/api')


# ─── Templates ───────────────────────────────────────────────────────────────

@api_bp.route('/templates')
@login_required
def get_templates():
    templates = ReportTemplate.query.filter_by(is_active=True).all()
    return jsonify([t.to_dict() for t in templates])


@api_bp.route('/templates/<int:template_id>')
@login_required
def get_template(template_id):
    template = ReportTemplate.query.get_or_404(template_id)
    return jsonify(template.to_dict())


# ─── Reports ─────────────────────────────────────────────────────────────────

@api_bp.route('/reports')
@login_required
def get_reports():
    if current_user.is_admin():
        reports = Report.query.order_by(Report.created_at.desc()).all()
    else:
        reports = Report.query.filter_by(user_id=current_user.id).order_by(Report.created_at.desc()).all()
    return jsonify([r.to_dict() for r in reports])


@api_bp.route('/reports/<int:report_id>')
@login_required
def get_report(report_id):
    report = Report.query.get_or_404(report_id)
    if report.user_id != current_user.id and not current_user.is_admin():
        return jsonify({'error': 'Unauthorized'}), 403
    return jsonify(report.to_dict())


# ─── Statistics & Analytics ──────────────────────────────────────────────────

@api_bp.route('/stats')
@login_required
def get_stats():
    if current_user.is_admin():
        total = Report.query.count()
        approved = Report.query.filter_by(status='approved').count()
        rejected = Report.query.filter_by(status='rejected').count()
        pending = Report.query.filter_by(status='pending').count()
        draft = Report.query.filter_by(status='draft').count()
    else:
        total = Report.query.filter_by(user_id=current_user.id).count()
        approved = Report.query.filter_by(user_id=current_user.id, status='approved').count()
        rejected = Report.query.filter_by(user_id=current_user.id, status='rejected').count()
        pending = Report.query.filter_by(user_id=current_user.id, status='pending').count()
        draft = Report.query.filter_by(user_id=current_user.id, status='draft').count()

    return jsonify({
        'total': total,
        'approved': approved,
        'rejected': rejected,
        'pending': pending,
        'draft': draft,
        'approval_rate': round((approved / total * 100) if total > 0 else 0, 1),
    })


@api_bp.route('/analytics/charts')
@login_required
def get_chart_data():
    """Return chart data for the dashboard."""
    days = request.args.get('days', 30, type=int)
    start_date = datetime.utcnow() - timedelta(days=days)

    base_query = Report.query
    if not current_user.is_admin():
        base_query = base_query.filter_by(user_id=current_user.id)

    # Reports over time (daily counts)
    reports = base_query.filter(Report.created_at >= start_date).order_by(Report.created_at).all()

    daily_data = {}
    for r in reports:
        day = r.created_at.strftime('%Y-%m-%d')
        if day not in daily_data:
            daily_data[day] = {'date': day, 'total': 0, 'approved': 0, 'rejected': 0, 'buy': 0, 'sell': 0}
        daily_data[day]['total'] += 1
        if r.status == 'approved':
            daily_data[day]['approved'] += 1
        elif r.status == 'rejected':
            daily_data[day]['rejected'] += 1
        if r.transaction_type == 'buy':
            daily_data[day]['buy'] += 1
        else:
            daily_data[day]['sell'] += 1

    timeline = list(daily_data.values())

    # Status distribution
    all_reports = base_query.all()
    status_counts = {'approved': 0, 'rejected': 0, 'pending': 0, 'draft': 0}
    type_counts = {'buy': 0, 'sell': 0}
    score_distribution = {'excellent': 0, 'good': 0, 'fair': 0, 'poor': 0}

    scores_list = []
    for r in all_reports:
        status_counts[r.status] = status_counts.get(r.status, 0) + 1
        type_counts[r.transaction_type] = type_counts.get(r.transaction_type, 0) + 1
        scores_list.append(r.total_score)
        if r.total_score >= 80:
            score_distribution['excellent'] += 1
        elif r.total_score >= 60:
            score_distribution['good'] += 1
        elif r.total_score >= 40:
            score_distribution['fair'] += 1
        else:
            score_distribution['poor'] += 1

    avg_score = round(sum(scores_list) / len(scores_list), 1) if scores_list else 0

    # Weekly comparison
    now = datetime.utcnow()
    this_week_start = now - timedelta(days=now.weekday())
    last_week_start = this_week_start - timedelta(days=7)

    this_week_q = base_query.filter(Report.created_at >= this_week_start)
    last_week_q = base_query.filter(
        Report.created_at >= last_week_start,
        Report.created_at < this_week_start
    )

    this_week_count = this_week_q.count()
    last_week_count = last_week_q.count()

    if last_week_count > 0:
        week_change = round(((this_week_count - last_week_count) / last_week_count) * 100, 1)
    else:
        week_change = 100 if this_week_count > 0 else 0

    # Monthly comparison
    this_month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    last_month_start = (this_month_start - timedelta(days=1)).replace(day=1)

    this_month_count = base_query.filter(Report.created_at >= this_month_start).count()
    last_month_count = base_query.filter(
        Report.created_at >= last_month_start,
        Report.created_at < this_month_start
    ).count()

    if last_month_count > 0:
        month_change = round(((this_month_count - last_month_count) / last_month_count) * 100, 1)
    else:
        month_change = 100 if this_month_count > 0 else 0

    # Recent scores for sparkline (last 10)
    recent_reports = base_query.order_by(Report.created_at.desc()).limit(10).all()
    sparkline_data = [r.total_score for r in reversed(recent_reports)]

    return jsonify({
        'timeline': timeline,
        'status_distribution': status_counts,
        'type_distribution': type_counts,
        'score_distribution': score_distribution,
        'avg_score': avg_score,
        'week_change': week_change,
        'month_change': month_change,
        'this_week_count': this_week_count,
        'this_month_count': this_month_count,
        'sparkline': sparkline_data,
    })


# ─── Global Search ───────────────────────────────────────────────────────────

@api_bp.route('/search')
@login_required
def global_search():
    q = request.args.get('q', '').strip()
    if len(q) < 2:
        return jsonify({'results': []})

    results = []
    pattern = f'%{q}%'

    # Search reports
    report_query = Report.query.filter(
        or_(
            Report.title.ilike(pattern),
            Report.submitted_by.ilike(pattern),
            Report.notes.ilike(pattern),
        )
    )
    if not current_user.is_admin():
        report_query = report_query.filter_by(user_id=current_user.id)

    for r in report_query.limit(8).all():
        results.append({
            'type': 'report',
            'icon': '📋',
            'title': r.title,
            'subtitle': f'Puan: {r.total_score}% · {r.status.capitalize()}',
            'url': f'/report/{r.id}',
            'id': r.id,
        })

    # Search templates
    for t in ReportTemplate.query.filter(
        or_(
            ReportTemplate.name.ilike(pattern),
            ReportTemplate.description.ilike(pattern),
        )
    ).limit(5).all():
        results.append({
            'type': 'template',
            'icon': '🗂️',
            'title': t.name,
            'subtitle': f'Eşik: {t.threshold}%',
            'url': '/admin/templates' if current_user.is_admin() else '#',
            'id': t.id,
        })

    # Search users (admin only)
    if current_user.is_admin():
        for u in User.query.filter(
            or_(
                User.username.ilike(pattern),
                User.email.ilike(pattern),
            )
        ).limit(5).all():
            results.append({
                'type': 'user',
                'icon': '👤',
                'title': u.username,
                'subtitle': f'{u.email} · {u.role}',
                'url': '/admin/users',
                'id': u.id,
            })

    return jsonify({'results': results, 'query': q})


# ─── Notifications ───────────────────────────────────────────────────────────

@api_bp.route('/notifications')
@login_required
def get_notifications():
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)
    notifications = Notification.query.filter_by(user_id=current_user.id).order_by(
        Notification.created_at.desc()
    ).paginate(page=page, per_page=per_page, error_out=False)

    unread_count = Notification.query.filter_by(user_id=current_user.id, is_read=False).count()

    return jsonify({
        'notifications': [n.to_dict() for n in notifications.items],
        'unread_count': unread_count,
        'total': notifications.total,
        'page': notifications.page,
        'pages': notifications.pages,
    })


@api_bp.route('/notifications/unread-count')
@login_required
def unread_count():
    count = Notification.query.filter_by(user_id=current_user.id, is_read=False).count()
    return jsonify({'count': count})


@api_bp.route('/notifications/<int:notif_id>/read', methods=['POST'])
@login_required
def mark_notification_read(notif_id):
    n = Notification.query.get_or_404(notif_id)
    if n.user_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    n.is_read = True
    db.session.commit()
    return jsonify({'success': True})


@api_bp.route('/notifications/read-all', methods=['POST'])
@login_required
def mark_all_read():
    Notification.query.filter_by(user_id=current_user.id, is_read=False).update({'is_read': True})
    db.session.commit()
    return jsonify({'success': True})


# ─── Export ──────────────────────────────────────────────────────────────────

@api_bp.route('/export/reports/csv')
@login_required
def export_csv():
    if current_user.is_admin():
        reports = Report.query.order_by(Report.created_at.desc()).all()
    else:
        reports = Report.query.filter_by(user_id=current_user.id).order_by(Report.created_at.desc()).all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['ID', 'Başlık', 'Tür', 'Puan', 'Eşik', 'Durum', 'Gönderen', 'E-posta', 'Tarih'])
    for r in reports:
        writer.writerow([
            r.id, r.title, r.transaction_type, r.total_score, r.threshold,
            r.status, r.submitted_by, r.submitted_email,
            r.created_at.strftime('%Y-%m-%d %H:%M') if r.created_at else ''
        ])

    response = make_response(output.getvalue())
    response.headers['Content-Type'] = 'text/csv; charset=utf-8'
    response.headers['Content-Disposition'] = f'attachment; filename=raporlar_{datetime.now().strftime("%Y%m%d")}.csv'

    from audit_helpers import log_action
    log_action('export_csv', 'report', f'Exported {len(reports)} reports as CSV')
    return response


@api_bp.route('/export/reports/excel')
@login_required
def export_excel():
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    except ImportError:
        return jsonify({'error': 'openpyxl kütüphanesi yüklü değil'}), 500

    if current_user.is_admin():
        reports = Report.query.order_by(Report.created_at.desc()).all()
    else:
        reports = Report.query.filter_by(user_id=current_user.id).order_by(Report.created_at.desc()).all()

    wb = Workbook()
    ws = wb.active
    ws.title = "Raporlar"

    # Styling
    header_font = Font(name='Inter', bold=True, size=11, color='FFFFFF')
    header_fill = PatternFill(start_color='7C6FFF', end_color='7C6FFF', fill_type='solid')
    header_align = Alignment(horizontal='center', vertical='center')
    thin_border = Border(
        left=Side(style='thin', color='E0E0E0'),
        right=Side(style='thin', color='E0E0E0'),
        top=Side(style='thin', color='E0E0E0'),
        bottom=Side(style='thin', color='E0E0E0'),
    )

    headers = ['ID', 'Başlık', 'Tür', 'Puan', 'Eşik', 'Durum', 'Gönderen', 'E-posta', 'Notlar', 'Tarih']
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_align
        cell.border = thin_border

    status_map = {'approved': 'Onaylandı', 'rejected': 'Reddedildi', 'pending': 'Beklemede', 'draft': 'Taslak'}
    type_map = {'buy': 'Alım', 'sell': 'Satım'}

    for row, r in enumerate(reports, 2):
        data = [
            r.id, r.title, type_map.get(r.transaction_type, r.transaction_type),
            r.total_score, r.threshold, status_map.get(r.status, r.status),
            r.submitted_by, r.submitted_email, r.notes or '',
            r.created_at.strftime('%Y-%m-%d %H:%M') if r.created_at else ''
        ]
        for col, value in enumerate(data, 1):
            cell = ws.cell(row=row, column=col, value=value)
            cell.border = thin_border

        # Color-code score
        score_cell = ws.cell(row=row, column=4)
        if r.total_score >= r.threshold:
            score_cell.font = Font(color='22C583', bold=True)
        else:
            score_cell.font = Font(color='FF0066', bold=True)

    # Auto-width
    for col_cells in ws.columns:
        max_len = max(len(str(cell.value or '')) for cell in col_cells)
        ws.column_dimensions[col_cells[0].column_letter].width = min(max_len + 4, 40)

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)

    response = make_response(output.getvalue())
    response.headers['Content-Type'] = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    response.headers['Content-Disposition'] = f'attachment; filename=raporlar_{datetime.now().strftime("%Y%m%d")}.xlsx'

    from audit_helpers import log_action
    log_action('export_excel', 'report', f'Exported {len(reports)} reports as Excel')
    return response


@api_bp.route('/export/report/<int:report_id>/csv')
@login_required
def export_single_report_csv(report_id):
    report = Report.query.get_or_404(report_id)
    if report.user_id != current_user.id and not current_user.is_admin():
        return jsonify({'error': 'Unauthorized'}), 403

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Rapor Bilgileri'])
    writer.writerow(['ID', report.id])
    writer.writerow(['Başlık', report.title])
    writer.writerow(['Tür', report.transaction_type])
    writer.writerow(['Puan', report.total_score])
    writer.writerow(['Eşik', report.threshold])
    writer.writerow(['Durum', report.status])
    writer.writerow(['Gönderen', report.submitted_by])
    writer.writerow(['Tarih', report.created_at.strftime('%Y-%m-%d %H:%M') if report.created_at else ''])
    writer.writerow([])
    writer.writerow(['Kriterler'])
    writer.writerow(['Kriter', 'Kategori', 'Puan', 'Ağırlık', 'Yorum'])
    for c in report.criteria:
        writer.writerow([c.criterion_name, c.category or '', c.score, c.weight, c.comment or ''])

    response = make_response(output.getvalue())
    response.headers['Content-Type'] = 'text/csv; charset=utf-8'
    response.headers['Content-Disposition'] = f'attachment; filename=rapor_{report.id}.csv'
    return response


# ─── Admin Analytics (Control Panel) ─────────────────────────────────────────

@api_bp.route('/admin/analytics')
@login_required
def admin_analytics():
    """Return analytics data grouped by daily, monthly, or yearly period."""
    if not current_user.is_admin():
        return jsonify({'error': 'Admin access required'}), 403

    period = request.args.get('period', 'daily')  # daily | monthly | yearly
    now = datetime.utcnow()

    # Determine date range
    if period == 'daily':
        start_date = now - timedelta(days=30)
    elif period == 'monthly':
        start_date = now - timedelta(days=365)
    else:  # yearly
        start_date = now - timedelta(days=365 * 5)

    reports = Report.query.filter(Report.created_at >= start_date).order_by(Report.created_at).all()

    # Group by period
    grouped = {}
    for r in reports:
        if period == 'daily':
            key = r.created_at.strftime('%Y-%m-%d')
            label = r.created_at.strftime('%d/%m')
        elif period == 'monthly':
            key = r.created_at.strftime('%Y-%m')
            label = r.created_at.strftime('%b %Y')
        else:
            key = r.created_at.strftime('%Y')
            label = r.created_at.strftime('%Y')

        if key not in grouped:
            grouped[key] = {
                'key': key, 'label': label,
                'total': 0, 'approved': 0, 'rejected': 0, 'pending': 0, 'draft': 0,
                'buy': 0, 'sell': 0, 'scores': []
            }
        g = grouped[key]
        g['total'] += 1
        g[r.status] = g.get(r.status, 0) + 1
        g[r.transaction_type] = g.get(r.transaction_type, 0) + 1
        g['scores'].append(r.total_score)

    # Fill missing days for daily view
    if period == 'daily':
        for i in range(31):
            d = now - timedelta(days=30 - i)
            key = d.strftime('%Y-%m-%d')
            if key not in grouped:
                grouped[key] = {
                    'key': key, 'label': d.strftime('%d/%m'),
                    'total': 0, 'approved': 0, 'rejected': 0, 'pending': 0, 'draft': 0,
                    'buy': 0, 'sell': 0, 'scores': []
                }

    # Sort and compute avg scores
    timeline = sorted(grouped.values(), key=lambda x: x['key'])
    for entry in timeline:
        scores = entry.pop('scores')
        entry['avg_score'] = round(sum(scores) / len(scores), 1) if scores else 0

    # Overall summary
    all_scores = [r.total_score for r in reports]
    summary = {
        'total': len(reports),
        'approved': sum(1 for r in reports if r.status == 'approved'),
        'rejected': sum(1 for r in reports if r.status == 'rejected'),
        'pending': sum(1 for r in reports if r.status == 'pending'),
        'draft': sum(1 for r in reports if r.status == 'draft'),
        'avg_score': round(sum(all_scores) / len(all_scores), 1) if all_scores else 0,
    }

    # Score distribution
    score_distribution = {'excellent': 0, 'good': 0, 'fair': 0, 'poor': 0}
    for r in reports:
        if r.total_score >= 80:
            score_distribution['excellent'] += 1
        elif r.total_score >= 60:
            score_distribution['good'] += 1
        elif r.total_score >= 40:
            score_distribution['fair'] += 1
        else:
            score_distribution['poor'] += 1

    # Type distribution
    type_distribution = {
        'buy': sum(1 for r in reports if r.transaction_type == 'buy'),
        'sell': sum(1 for r in reports if r.transaction_type == 'sell'),
    }

    return jsonify({
        'period': period,
        'timeline': timeline,
        'summary': summary,
        'score_distribution': score_distribution,
        'type_distribution': type_distribution,
    })


# ─── Audit Logs (Admin) ─────────────────────────────────────────────────────

@api_bp.route('/audit-logs')
@login_required
def get_audit_logs():
    if not current_user.is_admin():
        return jsonify({'error': 'Admin access required'}), 403

    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 25, type=int)
    category = request.args.get('category', '')
    action = request.args.get('action', '')

    query = AuditLog.query
    if category:
        query = query.filter_by(category=category)
    if action:
        query = query.filter(AuditLog.action.ilike(f'%{action}%'))

    logs = query.order_by(AuditLog.created_at.desc()).paginate(page=page, per_page=per_page, error_out=False)

    return jsonify({
        'logs': [l.to_dict() for l in logs.items],
        'total': logs.total,
        'page': logs.page,
        'pages': logs.pages,
    })
