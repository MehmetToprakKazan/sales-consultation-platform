from flask_mail import Mail, Message
from flask import current_app, render_template_string

mail = Mail()

EMAIL_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
  <meta charset="UTF-8">
  <style>
    body { font-family: 'Segoe UI', Arial, sans-serif; background: #0f0f1a; color: #e0e0e0; margin: 0; padding: 0; }
    .container { max-width: 600px; margin: 40px auto; background: #1a1a2e; border-radius: 16px; overflow: hidden; border: 1px solid #2d2d4e; }
    .header { padding: 40px 30px; text-align: center; }
    .header-approved { background: linear-gradient(135deg, #10b981 0%, #059669 100%); }
    .header-rejected { background: linear-gradient(135deg, #ef4444 0%, #dc2626 100%); }
    .header h1 { color: white; margin: 0; font-size: 24px; font-weight: 700; }
    .header .badge { display: inline-block; background: rgba(255,255,255,0.2); border-radius: 50px; padding: 6px 18px; margin-top: 10px; color: white; font-size: 14px; }
    .body { padding: 30px; }
    .score-card { border-radius: 12px; padding: 20px; text-align: center; margin: 20px 0; }
    .score-card-approved { background: linear-gradient(135deg, #10b981 0%, #059669 100%); }
    .score-card-rejected { background: linear-gradient(135deg, #ef4444 0%, #dc2626 100%); }
    .score-card .score { font-size: 48px; font-weight: 800; color: white; }
    .score-card .label { color: rgba(255,255,255,0.8); font-size: 14px; margin-top: 4px; }
    .verdict-box { border-radius: 12px; padding: 20px; text-align: center; margin: 20px 0; font-size: 18px; font-weight: 700; color: white; }
    .verdict-approved { background: linear-gradient(135deg, #10b981 0%, #059669 100%); }
    .verdict-rejected { background: linear-gradient(135deg, #ef4444 0%, #dc2626 100%); }
    .info-row { display: flex; justify-content: space-between; padding: 12px 0; border-bottom: 1px solid #2d2d4e; }
    .info-row:last-child { border-bottom: none; }
    .info-label { color: #8888aa; font-size: 13px; }
    .info-value { color: #e0e0e0; font-size: 13px; font-weight: 600; }
    .criteria-table { width: 100%; border-collapse: collapse; margin-top: 20px; }
    .criteria-table th { background: #2d2d4e; padding: 10px 14px; text-align: left; font-size: 12px; color: #8888aa; text-transform: uppercase; }
    .criteria-table td { padding: 10px 14px; border-bottom: 1px solid #2d2d4e; font-size: 13px; }
    .criteria-table tr:last-child td { border-bottom: none; }
    .footer { background: #0f0f1a; padding: 20px 30px; text-align: center; color: #555577; font-size: 12px; }
    .type-badge { display: inline-block; padding: 4px 12px; border-radius: 50px; font-size: 12px; font-weight: 700; text-transform: uppercase; }
    .type-buy { background: #10b981; color: white; }
    .type-sell { background: #f59e0b; color: white; }
  </style>
</head>
<body>
  <div class="container">
    <div class="header {{ 'header-approved' if is_approved else 'header-rejected' }}">
      <h1>{{ '✅' if is_approved else '❌' }} {{ 'Purchase' if report.transaction_type == 'buy' else 'Sales' }} Consultation Report</h1>
      <div class="badge">{{ 'Raporunuz Onaylandı' if is_approved else 'Raporunuz Reddedildi' }}</div>
    </div>
    <div class="body">
      <div class="verdict-box {{ 'verdict-approved' if is_approved else 'verdict-rejected' }}">
        {{ 'Your report has been approved' if is_approved else 'Your report has been rejected' }}
      </div>

      <div class="score-card {{ 'score-card-approved' if is_approved else 'score-card-rejected' }}">
        <div class="score">{{ report.total_score }}%</div>
        <div class="label">Consultation Score (Threshold: {{ report.threshold }}%)</div>
      </div>

      <div class="info-row">
        <span class="info-label">Report Title</span>
        <span class="info-value">{{ report.title }}</span>
      </div>
      <div class="info-row">
        <span class="info-label">Transaction Type</span>
        <span class="info-value">
          <span class="type-badge type-{{ report.transaction_type }}">{{ report.transaction_type }}</span>
        </span>
      </div>
      <div class="info-row">
        <span class="info-label">Submitted By</span>
        <span class="info-value">{{ report.submitted_by }}</span>
      </div>
      <div class="info-row">
        <span class="info-label">Contact Email</span>
        <span class="info-value">{{ report.submitted_email }}</span>
      </div>
      <div class="info-row">
        <span class="info-label">Date</span>
        <span class="info-value">{{ report.created_at.strftime('%B %d, %Y %H:%M UTC') }}</span>
      </div>

      {% if report.notes %}
      <div class="info-row">
        <span class="info-label">Notes</span>
        <span class="info-value">{{ report.notes }}</span>
      </div>
      {% endif %}

      {% if report.criteria %}
      <h3 style="color: #8888aa; font-size: 13px; text-transform: uppercase; margin-top: 24px; margin-bottom: 8px;">Evaluation Criteria</h3>
      <table class="criteria-table">
        <thead>
          <tr>
            <th>Criterion</th>
            <th>Category</th>
            <th>Score</th>
            <th>Weight</th>
          </tr>
        </thead>
        <tbody>
          {% for c in report.criteria %}
          <tr>
            <td>{{ c.criterion_name }}</td>
            <td style="color: #8888aa;">{{ c.category or '—' }}</td>
            <td style="color: {{ '#10b981' if is_approved else '#ef4444' }}; font-weight: 700;">{{ c.score }}/10</td>
            <td>×{{ c.weight }}</td>
          </tr>
          {% endfor %}
        </tbody>
      </table>
      {% endif %}
    </div>
    <div class="footer">
      This email was automatically generated by the Consultation Platform.<br>
      Report ID: #{{ report.id }}
    </div>
  </div>
</body>
</html>
"""

VERIFICATION_EMAIL_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
  <meta charset="UTF-8">
  <style>
    body { font-family: 'Segoe UI', Arial, sans-serif; background: #0f0f1a; color: #e0e0e0; margin: 0; padding: 0; }
    .container { max-width: 520px; margin: 40px auto; background: #1a1a2e; border-radius: 16px; overflow: hidden; border: 1px solid #2d2d4e; }
    .header { padding: 36px 30px; text-align: center; background: linear-gradient(135deg, #6366f1 0%, #8b5cf6 100%); }
    .header h1 { color: white; margin: 0; font-size: 22px; font-weight: 700; }
    .header p { color: rgba(255,255,255,0.8); margin-top: 6px; font-size: 14px; }
    .body { padding: 36px 30px; text-align: center; }
    .code-box {
      display: inline-block; background: linear-gradient(135deg, #6366f1 0%, #8b5cf6 100%);
      border-radius: 12px; padding: 20px 40px; margin: 24px 0;
      font-size: 36px; font-weight: 800; letter-spacing: 8px; color: white;
      box-shadow: 0 8px 32px rgba(99, 102, 241, 0.3);
    }
    .info { color: #8888aa; font-size: 13px; margin-top: 16px; line-height: 1.6; }
    .footer { background: #0f0f1a; padding: 20px 30px; text-align: center; color: #555577; font-size: 12px; }
  </style>
</head>
<body>
  <div class="container">
    <div class="header">
      <h1>🔐 E-posta Doğrulama</h1>
      <p>{{ purpose }}</p>
    </div>
    <div class="body">
      <p style="color: #e0e0e0; font-size: 15px;">Merhaba <strong>{{ username }}</strong>,</p>
      <p style="color: #9090b8; font-size: 14px; margin-top: 8px;">Doğrulama kodunuz:</p>
      <div class="code-box">{{ code }}</div>
      <p class="info">Bu kod <strong>10 dakika</strong> içinde geçerliliğini yitirecektir.<br>Bu işlemi siz başlatmadıysanız, lütfen bu e-postayı görmezden gelin.</p>
    </div>
    <div class="footer">
      Bu e-posta SalesPro platformu tarafından otomatik olarak gönderilmiştir.
    </div>
  </div>
</body>
</html>
"""


def send_threshold_email(report, recipient_emails):
    """Send notification email with approval/rejection status based on threshold."""
    try:
        is_approved = report.threshold_met()
        html_body = render_template_string(EMAIL_TEMPLATE, report=report, is_approved=is_approved)

        transaction_label = "Purchase" if report.transaction_type == 'buy' else "Sales"
        if is_approved:
            subject = f"[{transaction_label} Consultation] ✅ Report Approved — {report.title}"
        else:
            subject = f"[{transaction_label} Consultation] ❌ Report Rejected — {report.title}"

        msg = Message(
            subject=subject,
            recipients=recipient_emails,
            html=html_body,
            sender=current_app.config.get('MAIL_DEFAULT_SENDER', current_app.config.get('MAIL_USERNAME')),
        )
        mail.send(msg)
        return True
    except Exception as e:
        current_app.logger.error(f"Failed to send email: {e}")
        return False


def send_verification_email(email, code, username, purpose='Hesap Doğrulama'):
    """Send a verification code email for registration or profile changes."""
    try:
        html_body = render_template_string(
            VERIFICATION_EMAIL_TEMPLATE,
            code=code,
            username=username,
            purpose=purpose,
        )
        msg = Message(
            subject=f'[SalesPro] 🔐 Doğrulama Kodu — {code}',
            recipients=[email],
            html=html_body,
            sender=current_app.config.get('MAIL_DEFAULT_SENDER', current_app.config.get('MAIL_USERNAME')),
        )
        mail.send(msg)
        return True
    except Exception as e:
        current_app.logger.error(f"Failed to send verification email: {e}")
        return False
