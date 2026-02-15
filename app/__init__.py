"""Flask application factory."""
import os
from flask import Flask
from flask_login import LoginManager
from app.config import Config
from app.models import close_db, init_db, User


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    os.makedirs(app.config.get('UPLOAD_FOLDER', 'uploads'), exist_ok=True)

    login_manager = LoginManager()
    login_manager.login_view = 'auth.login'
    login_manager.login_message = 'ログインが必要です。'
    login_manager.init_app(app)

    @login_manager.user_loader
    def load_user(user_id):
        return User.get_by_id(int(user_id))

    app.teardown_appcontext(close_db)

    with app.app_context():
        init_db()

    from app.auth.routes import auth_bp
    from app.main.routes import main_bp
    from app.associations.routes import associations_bp
    from app.dentists.routes import dentists_bp
    from app.clubs.routes import clubs_bp
    from app.settlements.routes import settlements_bp
    from app.reports.routes import reports_bp
    from app.transfers.routes import transfers_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(associations_bp)
    app.register_blueprint(dentists_bp)
    app.register_blueprint(clubs_bp)
    app.register_blueprint(settlements_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(transfers_bp)

    return app
