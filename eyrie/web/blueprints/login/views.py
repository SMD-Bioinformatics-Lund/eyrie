"""Manage user authentication."""

import logging

from flask import (
    Blueprint,
    flash,
    make_response,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from ....api.http import HTTPException as ApiError
from ....api.models.auth import LoginRequest
from ....api.routes.auth import log_in
from ...auth import jwt_required, set_jwt_cookie, clear_jwt_cookie
from ...config import settings
from ...utils.links import local_path
from ...data import serve_shared_static, serve_blueprint_static

LOG = logging.getLogger(__name__)

bp = Blueprint(
    "login",
    __name__,
    template_folder="templates",
    static_folder="static",
    static_url_path="/login",
)


def get_auth_token(username: str, password: str):
    """A login token for the user, or None if the username or password is wrong or the account is disabled"""
    try:
        return log_in(LoginRequest(username=username, password=password))['access_token']
    except ApiError as e:
        LOG.info(f"Login refused for {username}: {e.detail}")
        return None


@bp.route("/logout", methods=["GET", "POST"])
@jwt_required
def logout():
    """Logout user by clearing JWT cookie."""
    response = make_response(redirect(url_for("login.login")))
    clear_jwt_cookie(response)
    return response


@bp.route("/login", methods=["GET", "POST"])
def login():
    """Login a user."""
    if "next" in request.args:
        session["next_url"] = local_path(request.args["next"])

    if request.method == "POST":
        username = request.form.get("username")
        password = request.form.get("password")

        if not username or not password:
            flash("Username and password are required", "error")
            return redirect(url_for("login.login"))

        try:
            token = get_auth_token(username, password)

            if token:
                LOG.info(f"User {username} logged in successfully")

                # Determine redirect URL
                next_url = session.pop("next_url", None)
                if next_url:
                    response = make_response(redirect(next_url))
                else:
                    response = make_response(redirect(url_for('samples.samples_page')))

                # Set JWT cookie
                set_jwt_cookie(response, token)

                return response

            else:
                flash("Invalid username or password", "error")
                return redirect(url_for("login.login"))

        except Exception as e:
            LOG.error(f"Login error: {str(e)}")
            flash("Login failed. Please try again.", "error")
            return redirect(url_for("login.login"))

    return render_template(
        "login.html",
        title="Login",
        https_required=settings.jwt_cookie_secure,
    )


@bp.route("/shared/static/<path:filename>", methods=['GET'])
def serve_shared_static_endpoint(filename):
    """Serve shared static assets"""
    return serve_shared_static(filename)


@bp.route("/blueprints/<blueprint>/<path:filename>", methods=['GET'])
def serve_blueprint_static_endpoint(blueprint, filename):
    """Serve blueprint-specific static assets"""
    return serve_blueprint_static(blueprint, filename)
