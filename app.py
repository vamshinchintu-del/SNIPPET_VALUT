import re

import click
from flask import Flask, abort, flash, redirect, render_template, request, url_for
from flask_login import LoginManager, current_user, login_required, login_user, logout_user
from flask_wtf.csrf import CSRFError, CSRFProtect
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from config import Config
from extensions import db

csrf = CSRFProtect()
login_manager = LoginManager()
login_manager.login_view = "login"
login_manager.login_message = "Please sign in to access your vault."
login_manager.login_message_category = "info"

LANGUAGES = [
    "Python", "Java", "JavaScript", "C", "C++", "HTML", "CSS", "PHP",
    "SQL", "Bash", "Go", "Rust", "TypeScript", "JSON",
]


def create_app(config_object=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(config_object or Config)

    db.init_app(app)
    csrf.init_app(app)
    login_manager.init_app(app)

    from models import Snippet, User

    @login_manager.user_loader
    def load_user(user_id):
        try:
            return db.session.get(User, int(user_id))
        except (TypeError, ValueError):
            return None

    with app.app_context():
        db.create_all()

    @app.context_processor
    def inject_languages():
        return {"languages": LANGUAGES}

    @app.route("/")
    def index():
        public_count = Snippet.query.filter_by(visibility="public").count()
        return render_template("index.html", public_count=public_count)

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard"))
        if request.method == "POST":
            username = request.form.get("username", "").strip()
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            confirm = request.form.get("confirm_password", "")
            error = _validate_account(username, email, password)
            if not error and password != confirm:
                error = "Passwords do not match."
            if not error and User.query.filter_by(username=username).first():
                error = "That username is already taken."
            if not error and User.query.filter_by(email=email).first():
                error = "An account with that email already exists."
            if error:
                flash(error, "error")
            else:
                user = User(username=username, email=email)
                user.set_password(password)
                db.session.add(user)
                try:
                    db.session.commit()
                    login_user(user)
                    flash("Your vault is ready. Welcome aboard!", "success")
                    return redirect(url_for("dashboard"))
                except IntegrityError:
                    db.session.rollback()
                    flash("That username or email is already in use.", "error")
                except SQLAlchemyError:
                    db.session.rollback()
                    app.logger.exception("Unable to create user account")
                    flash("We couldn't create your account. Please try again.", "error")
        return render_template("register.html")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard"))
        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            user = User.query.filter_by(email=email).first()
            if user and user.check_password(password):
                login_user(user, remember=request.form.get("remember") == "on")
                next_url = request.args.get("next", "")
                if next_url.startswith("/") and not next_url.startswith("//"):
                    return redirect(next_url)
                flash("Welcome back.", "success")
                return redirect(url_for("dashboard"))
            flash("Email or password is incorrect.", "error")
        return render_template("login.html")

    @app.post("/logout")
    @login_required
    def logout():
        logout_user()
        flash("You have been signed out.", "info")
        return redirect(url_for("index"))

    @app.route("/dashboard")
    @login_required
    def dashboard():
        own = Snippet.query.filter_by(user_id=current_user.id)
        snippets = own.order_by(Snippet.created_at.desc()).limit(6).all()
        total = own.count()
        languages_count = db.session.query(Snippet.language).filter_by(
            user_id=current_user.id
        ).distinct().count()
        favorites_count = own.filter_by(is_favorite=True).count()
        return render_template(
            "dashboard.html",
            snippets=snippets,
            total=total,
            languages_count=languages_count,
            favorites_count=favorites_count,
        )

    @app.route("/snippets")
    @login_required
    def snippet_list():
        scope = request.args.get("scope", "all")
        query = Snippet.query
        if scope == "public":
            query = query.filter_by(visibility="public")
        else:
            query = query.filter_by(user_id=current_user.id)
            if scope == "favorites":
                query = query.filter_by(is_favorite=True)
            else:
                scope = "all"

        search = request.args.get("q", "").strip()[:100]
        language = request.args.get("language", "").strip()
        tag = request.args.get("tag", "").strip()[:40]
        sort = request.args.get("sort", "newest")
        if search:
            term = f"%{search}%"
            query = query.filter(
                or_(
                    Snippet.title.ilike(term),
                    Snippet.description.ilike(term),
                    Snippet.code.ilike(term),
                    Snippet.language.ilike(term),
                )
            )
        if language in LANGUAGES:
            query = query.filter_by(language=language)
        if tag:
            normalized_tag = tag.replace(" ", "").lower()
            normalized_tags = func.replace(func.lower(Snippet.tags), " ", "")
            query = query.filter(
                func.instr("," + normalized_tags + ",", f",{normalized_tag},") > 0
            )
        if sort == "oldest":
            query = query.order_by(Snippet.created_at.asc())
        else:
            sort = "newest"
            query = query.order_by(Snippet.created_at.desc())
        snippets = query.all()
        return render_template(
            "snippets.html",
            snippets=snippets,
            scope=scope,
            search=search,
            selected_language=language,
            selected_tag=tag,
            sort=sort,
        )

    @app.route("/snippets/new", methods=["GET", "POST"])
    @login_required
    def add_snippet():
        if request.method == "POST":
            data, error = _snippet_form_data(request.form)
            if error:
                flash(error, "error")
            else:
                snippet = Snippet(**data, owner=current_user)
                db.session.add(snippet)
                try:
                    db.session.commit()
                    flash("Snippet saved to your vault.", "success")
                    return redirect(url_for("view_snippet", snippet_id=snippet.id))
                except SQLAlchemyError:
                    db.session.rollback()
                    app.logger.exception("Unable to save snippet")
                    flash("We couldn't save that snippet. Please try again.", "error")
        return render_template("add_snippet.html")

    @app.route("/snippets/<int:snippet_id>")
    @login_required
    def view_snippet(snippet_id):
        snippet = db.get_or_404(Snippet, snippet_id)
        _ensure_visible(snippet)
        return render_template("view_snippet.html", snippet=snippet)

    @app.route("/snippets/<int:snippet_id>/edit", methods=["GET", "POST"])
    @login_required
    def edit_snippet(snippet_id):
        snippet = db.get_or_404(Snippet, snippet_id)
        _ensure_owner(snippet)
        if request.method == "POST":
            data, error = _snippet_form_data(request.form)
            if error:
                flash(error, "error")
            else:
                for key, value in data.items():
                    setattr(snippet, key, value)
                try:
                    db.session.commit()
                    flash("Your changes have been saved.", "success")
                    return redirect(url_for("view_snippet", snippet_id=snippet.id))
                except SQLAlchemyError:
                    db.session.rollback()
                    app.logger.exception("Unable to update snippet")
                    flash("We couldn't update that snippet. Please try again.", "error")
        return render_template("edit_snippet.html", snippet=snippet)

    @app.post("/snippets/<int:snippet_id>/delete")
    @login_required
    def delete_snippet(snippet_id):
        snippet = db.get_or_404(Snippet, snippet_id)
        _ensure_owner(snippet)
        try:
            db.session.delete(snippet)
            db.session.commit()
            flash("Snippet deleted.", "success")
        except SQLAlchemyError:
            db.session.rollback()
            app.logger.exception("Unable to delete snippet")
            flash("We couldn't delete that snippet. Please try again.", "error")
        return redirect(url_for("snippet_list"))

    @app.post("/snippets/<int:snippet_id>/favorite")
    @login_required
    def toggle_favorite(snippet_id):
        snippet = db.get_or_404(Snippet, snippet_id)
        _ensure_owner(snippet)
        snippet.is_favorite = not snippet.is_favorite
        try:
            db.session.commit()
            flash(
                "Added to favorites." if snippet.is_favorite else "Removed from favorites.",
                "success",
            )
        except SQLAlchemyError:
            db.session.rollback()
            app.logger.exception("Unable to update snippet favorite")
            flash("We couldn't update that favorite. Please try again.", "error")
        destination = request.form.get("next", "")
        if destination in ("dashboard", "snippets", "view"):
            return redirect(
                url_for(
                    {"dashboard": "dashboard", "snippets": "snippet_list", "view": "view_snippet"}[destination],
                    **({"snippet_id": snippet.id} if destination == "view" else {}),
                )
            )
        return redirect(url_for("snippet_list", scope="favorites"))

    @app.route("/profile", methods=["GET", "POST"])
    @login_required
    def profile():
        if request.method == "POST":
            username = request.form.get("username", "").strip()
            email = request.form.get("email", "").strip().lower()
            error = _validate_profile(username, email)
            if not error and User.query.filter(
                User.username == username, User.id != current_user.id
            ).first():
                error = "That username is already taken."
            if not error and User.query.filter(
                User.email == email, User.id != current_user.id
            ).first():
                error = "That email is already in use."
            if error:
                flash(error, "error")
            else:
                current_user.username = username
                current_user.email = email
                try:
                    db.session.commit()
                    flash("Profile updated.", "success")
                except IntegrityError:
                    db.session.rollback()
                    flash("That username or email is already in use.", "error")
                except SQLAlchemyError:
                    db.session.rollback()
                    app.logger.exception("Unable to update profile")
                    flash("We couldn't update your profile. Please try again.", "error")
        total = Snippet.query.filter_by(user_id=current_user.id).count()
        favorites = Snippet.query.filter_by(
            user_id=current_user.id, is_favorite=True
        ).count()
        return render_template("profile.html", total=total, favorites=favorites)

    @app.errorhandler(CSRFError)
    def handle_csrf_error(error):
        flash("Your form expired or was invalid. Please try again.", "error")
        return render_template("error.html", code=400, message="Please refresh and try again."), 400

    @app.errorhandler(404)
    def not_found(error):
        return render_template("error.html", code=404, message="We couldn't find that page."), 404

    @app.errorhandler(500)
    def server_error(error):
        db.session.rollback()
        app.logger.exception("Unexpected application error")
        return render_template(
            "error.html", code=500, message="Something went wrong on our end."
        ), 500

    @app.cli.command("init-db")
    def init_db_command():
        db.create_all()
        click.echo("Database tables are ready.")

    return app


def _validate_account(username, email, password):
    error = _validate_profile(username, email)
    if error:
        return error
    if len(password) < 8 or len(password) > 128:
        return "Password must be between 8 and 128 characters."
    return None


def _validate_profile(username, email):
    if not re.fullmatch(r"[A-Za-z0-9_]{3,40}", username):
        return "Username must be 3–40 characters using letters, numbers, or underscores."
    if len(email) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return "Enter a valid email address."
    return None


def _snippet_form_data(form):
    title = form.get("title", "").strip()
    description = form.get("description", "").strip()
    language = form.get("language", "").strip()
    code = form.get("code", "")
    raw_tags = form.get("tags", "").strip()
    visibility = form.get("visibility", "private").strip()
    if not title or len(title) > 120:
        return None, "Title is required and must be 120 characters or fewer."
    if len(description) > 500:
        return None, "Description must be 500 characters or fewer."
    if language not in LANGUAGES:
        return None, "Choose a supported programming language."
    if not code.strip() or len(code) > 100_000:
        return None, "Code is required and must be 100,000 characters or fewer."
    if len(raw_tags) > 300:
        return None, "Tags must be 300 characters or fewer."
    if visibility not in ("private", "public"):
        return None, "Choose a valid visibility setting."
    tags = ", ".join(
        dict.fromkeys(
            tag.strip()[:30]
            for tag in raw_tags.split(",")
            if tag.strip()
        )
    )
    return {
        "title": title,
        "description": description,
        "language": language,
        "code": code,
        "tags": tags,
        "visibility": visibility,
    }, None


def _ensure_visible(snippet):
    if snippet.visibility != "public" and snippet.user_id != current_user.id:
        abort(404)


def _ensure_owner(snippet):
    if snippet.user_id != current_user.id:
        abort(404)


app = create_app()


if __name__ == "__main__":
    app.run(debug=app.config.get("DEBUG", False))
