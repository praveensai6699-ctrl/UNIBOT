import logging
from flask import Flask, jsonify
from flask_cors import CORS
from config import Config
from extensions import db, login_manager

def create_app(config_object=Config):
    app = Flask(__name__); app.config.from_object(config_object)
    db.init_app(app); login_manager.init_app(app)
    CORS(app, origins=[app.config["FRONTEND_ORIGIN"]], supports_credentials=True, allow_headers=["Content-Type", "X-CSRF-Token"])
    from app.models import User
    @login_manager.user_loader
    def load_user(user_id): return db.session.get(User, int(user_id))
    from app.routes import api
    app.register_blueprint(api)
    @app.after_request
    def headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"; response.headers["X-Frame-Options"] = "DENY"; response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"; return response
    @app.errorhandler(400)
    def bad_request(error): return jsonify(success=False, error="Invalid request."), 400
    @app.errorhandler(413)
    def request_too_large(error): return jsonify(success=False, error="Request exceeds the configured 8 MB upload limit."), 413
    logging.basicConfig(level=logging.INFO)
    return app
