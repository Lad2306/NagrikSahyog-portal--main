import asyncio
import os

from flask import Flask, redirect, render_template, send_from_directory

from app.config import Config
from app.database import create_tables, init_engine
from app.nosql import init_nosql
from app.routes.auth import auth_bp
from app.routes.citizen import citizen_bp
from app.routes.common import common_bp
from app.routes.funder import funder_bp
from app.routes.government import government_bp
from app.routes.university import university_bp


def create_app() -> Flask:
    root = os.path.dirname(os.path.dirname(__file__))
    os.makedirs(Config.DATA_DIR, exist_ok=True)
    os.makedirs(Config.UPLOAD_DIR, exist_ok=True)
    for folder in ("photos", "videos", "audio", "blueprints"):
        os.makedirs(os.path.join(Config.UPLOAD_DIR, folder), exist_ok=True)

    init_engine(Config.DATABASE_URL)
    init_nosql(Config.NOSQL_DIR, Config.MONGO_URI)
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        asyncio.run(create_tables())

    app = Flask(
        __name__,
        static_folder=os.path.join(root, "static"),
        template_folder=os.path.join(root, "templates"),
    )
    app.config.from_object(Config)
    app.config["TEMPLATES_AUTO_RELOAD"] = True
    app.jinja_env.auto_reload = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["SESSION_COOKIE_HTTPONLY"] = True

    app.register_blueprint(auth_bp, url_prefix="/api/auth")
    app.register_blueprint(citizen_bp, url_prefix="/api/citizen")
    app.register_blueprint(university_bp, url_prefix="/api/university")
    app.register_blueprint(funder_bp, url_prefix="/api/funder")
    app.register_blueprint(government_bp, url_prefix="/api/government")
    app.register_blueprint(common_bp, url_prefix="/api")

    @app.after_request
    def _geo_headers(resp):
        resp.headers["Permissions-Policy"] = "geolocation=(self)"
        return resp

    @app.get("/")
    def home():
        return redirect("/login")

    @app.get("/login")
    def login_page():
        return render_template("login.html")

    @app.get("/register")
    def register_page():
        return render_template("register.html")

    @app.get("/citizen")
    def citizen_page():
        return render_template("citizen.html")

    @app.get("/citizen/tracker")
    def tracker_page():
        return render_template("tracker.html")

    @app.get("/university")
    def university_page():
        return render_template("university.html")

    @app.get("/university/status")
    def university_status_page():
        return render_template("university-status.html")

    @app.get("/funder")
    def funder_page():
        return render_template("funder.html")

    @app.get("/government")
    def government_page():
        return render_template("government.html")

    @app.get("/profile")
    def profile_page():
        return render_template("profile.html")

    @app.get("/uploads/<path:filename>")
    def uploads(filename):
        return send_from_directory(Config.UPLOAD_DIR, filename)

    return app
