from flask import Blueprint, render_template
from flask_login import login_required, current_user
from models import ScanHistory

dashboard = Blueprint('dashboard', __name__)


@dashboard.route('/dashboard')
@login_required
def index():
    recent_scans = ScanHistory.query.order_by(
        ScanHistory.started_at.desc()
    ).limit(10).all()

    total_scans = ScanHistory.query.count()
    total_critical = sum(s.critical for s in ScanHistory.query.all())

    new_critical = ScanHistory.query.filter(
        ScanHistory.critical > 0,
        ScanHistory.status == "done"
    ).order_by(ScanHistory.started_at.desc()).limit(5).all()

    return render_template(
        'dashboard.html',
        user=current_user,
        recent_scans=recent_scans,
        total_scans=total_scans,
        total_critical=total_critical,
        new_critical=new_critical
    )
