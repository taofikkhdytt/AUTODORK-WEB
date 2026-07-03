from app import create_app, db
from models import User, ScanHistory

app = create_app()

with app.app_context():
    db.create_all()

    # Buat 4 akun default tim CSIRT
    users = [
        {'username': 'admin',   'password': 'csirt1234', 'role': 'admin'},
        {'username': 'csirt1',  'password': 'csirt1234', 'role': 'analyst'},
        {'username': 'csirt2',  'password': 'csirt1234', 'role': 'analyst'},
        {'username': 'csirt3',  'password': 'csirt1234', 'role': 'analyst'},
    ]

    for u in users:
        existing = User.query.filter_by(username=u['username']).first()
        if not existing:
            user = User(username=u['username'], role=u['role'])
            user.set_password(u['password'])
            db.session.add(user)

    db.session.commit()
    print("[✓] Database berhasil dibuat!")
    print("[✓] 4 akun CSIRT berhasil dibuat!")
    print("\nAkun default:")
    print("  admin  / csirt1234")
    print("  csirt1 / csirt1234")
    print("  csirt2 / csirt1234")
    print("  csirt3 / csirt1234")
