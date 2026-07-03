from flask import Blueprint, render_template, request, jsonify, redirect, url_for, flash
from flask_login import login_required, current_user
from app import db
from models import Domain, Label

domain_bp = Blueprint('domain', __name__)


# ─── DOMAIN ───

@domain_bp.route('/domains')
@login_required
def index():
    labels = Label.query.all()
    label_filter = request.args.get('label', 'ALL')

    if label_filter == 'ALL':
        domains = Domain.query.order_by(Domain.created_at.desc()).all()
    else:
        label = Label.query.filter_by(name=label_filter).first()
        domains = label.domains if label else []

    return render_template(
        'domains.html',
        user=current_user,
        domains=domains,
        labels=labels,
        active_label=label_filter
    )


@domain_bp.route('/domains/add', methods=['POST'])
@login_required
def add_domain():
    domain_name = request.form.get('domain', '').strip().lower()
    description = request.form.get('description', '').strip()
    label_ids = request.form.getlist('labels')

    if not domain_name:
        flash('Domain tidak boleh kosong!', 'danger')
        return redirect(url_for('domain.index'))

    existing = Domain.query.filter_by(domain=domain_name).first()
    if existing:
        flash(f'Domain {domain_name} sudah ada!', 'danger')
        return redirect(url_for('domain.index'))

    new_domain = Domain(
        domain=domain_name,
        description=description,
        added_by=current_user.username
    )

    for lid in label_ids:
        label = Label.query.get(int(lid))
        if label:
            new_domain.labels.append(label)

    db.session.add(new_domain)
    db.session.commit()
    flash(f'Domain {domain_name} berhasil ditambahkan!', 'success')
    return redirect(url_for('domain.index'))


@domain_bp.route('/domains/delete/<int:domain_id>', methods=['POST'])
@login_required
def delete_domain(domain_id):
    d = Domain.query.get(domain_id)
    if d:
        db.session.delete(d)
        db.session.commit()
        flash(f'Domain {d.domain} berhasil dihapus!', 'success')
    return redirect(url_for('domain.index'))


@domain_bp.route('/domains/edit/<int:domain_id>', methods=['POST'])
@login_required
def edit_domain(domain_id):
    d = Domain.query.get(domain_id)
    if not d:
        return redirect(url_for('domain.index'))

    description = request.form.get('description', '').strip()
    label_ids = request.form.getlist('labels')

    d.description = description
    d.labels = []
    for lid in label_ids:
        label = Label.query.get(int(lid))
        if label:
            d.labels.append(label)

    db.session.commit()
    flash(f'Domain {d.domain} berhasil diupdate!', 'success')
    return redirect(url_for('domain.index'))


# ─── LABEL ───

@domain_bp.route('/labels/add', methods=['POST'])
@login_required
def add_label():
    name = request.form.get('name', '').strip()
    color = request.form.get('color', '#3b82f6')

    if not name:
        flash('Nama label tidak boleh kosong!', 'danger')
        return redirect(url_for('domain.index'))

    existing = Label.query.filter_by(name=name).first()
    if existing:
        flash(f'Label {name} sudah ada!', 'danger')
        return redirect(url_for('domain.index'))

    new_label = Label(name=name, color=color, created_by=current_user.username)
    db.session.add(new_label)
    db.session.commit()
    flash(f'Label {name} berhasil dibuat!', 'success')
    return redirect(url_for('domain.index'))


@domain_bp.route('/labels/delete/<int:label_id>', methods=['POST'])
@login_required
def delete_label(label_id):
    label = Label.query.get(label_id)
    if label:
        db.session.delete(label)
        db.session.commit()
        flash(f'Label {label.name} berhasil dihapus!', 'success')
    return redirect(url_for('domain.index'))


# ─── API untuk scan page ───

@domain_bp.route('/api/domains')
@login_required
def api_domains():
    domains = Domain.query.order_by(Domain.domain).all()
    return jsonify([{
        'id': d.id,
        'domain': d.domain,
        'description': d.description,
        'labels': [{'name': l.name, 'color': l.color} for l in d.labels]
    } for d in domains])
