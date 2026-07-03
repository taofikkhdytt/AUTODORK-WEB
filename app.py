from flask import Flask
from dotenv import load_dotenv
import os
load_dotenv()
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_socketio import SocketIO

db = SQLAlchemy()
login_manager = LoginManager()
socketio = SocketIO()

def create_app():
    app = Flask(__name__)
    app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'csirt-diskominfo-jateng-2026')
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///autodork.db'
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

    db.init_app(app)
    login_manager.init_app(app)
    socketio.init_app(app, async_mode='eventlet')

    login_manager.login_view = 'auth.login'
    login_manager.login_message = 'Silakan login terlebih dahulu.'
# Auto-reset status Running saat server dinyalakan
    with app.app_context():
        from models import ScanHistory
        db.session.query(ScanHistory).filter_by(status='running').update({'status': 'error'})
        db.session.commit()

    from routes.auth import auth
    from routes.dashboard import dashboard
    from routes.scan import scan
    from routes.domain import domain_bp

    app.register_blueprint(auth)
    app.register_blueprint(dashboard)
    app.register_blueprint(scan)
    app.register_blueprint(domain_bp)

    return app
