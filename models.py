from app import db, login_manager
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(20), default='analyst')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class ScanHistory(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    domain = db.Column(db.String(200), nullable=False)
    scanned_by = db.Column(db.String(80), nullable=False)
    total_findings = db.Column(db.Integer, default=0)
    critical = db.Column(db.Integer, default=0)
    high = db.Column(db.Integer, default=0)
    medium = db.Column(db.Integer, default=0)
    low = db.Column(db.Integer, default=0)
    status = db.Column(db.String(20), default='running')
    started_at = db.Column(db.DateTime, default=datetime.utcnow)
    finished_at = db.Column(db.DateTime, nullable=True)
    result_file = db.Column(db.String(200), nullable=True)
    opd = db.Column(db.String(100), nullable=True)


def extract_opd(domain):
    """Ekstrak nama OPD dari domain/subdomain"""
    if not domain:
        return "unknown"
    parts = domain.split('.')
    # Hapus www
    if parts[0] == 'www':
        parts = parts[1:]
    # Selalu ambil bagian pertama sebagai OPD
    return parts[0].upper()


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))
# Tabel label
class Label(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), unique=True, nullable=False)
    color = db.Column(db.String(10), default='#3b82f6')
    created_by = db.Column(db.String(80), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

# Tabel many-to-many domain <-> label
domain_labels = db.Table('domain_labels',
    db.Column('domain_id', db.Integer, db.ForeignKey('domain.id')),
    db.Column('label_id', db.Integer, db.ForeignKey('label.id'))
)

# Tabel domain
class Domain(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    domain = db.Column(db.String(200), unique=True, nullable=False)
    description = db.Column(db.String(200), nullable=True)
    added_by = db.Column(db.String(80), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    labels = db.relationship('Label', secondary=domain_labels, backref='domains')
