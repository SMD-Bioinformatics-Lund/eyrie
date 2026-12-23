"""
JWT-based authentication module for Eyrie frontend.

This module provides JWT cookie-based authentication, replacing Flask-Login sessions.
The JWT stored in an HTTP-only cookie serves as the single source of truth.
"""

import logging
from functools import wraps
from typing import Any, Callable, Optional

from flask import abort, g, redirect, request, url_for

from ..api.http import HTTPException
from ..api.routes.auth import user_from_token
from .config import settings

LOG = logging.getLogger(__name__)

# Cookie name for JWT token
JWT_COOKIE_NAME = 'eyrie_jwt'


class JWTUser:
    """
    The signed-in user, for templates and views.
    """

    def __init__(self, username: str, role: str, email: str = '', user_id: str = ''):
        self.username = username
        self.role = role
        self.email = email
        self.user_id = user_id

    @property
    def is_authenticated(self) -> bool:
        """Always True for JWTUser instances - if we have a user, they're authenticated."""
        return True

    @property
    def is_admin(self) -> bool:
        """Check if user has admin role."""
        return self.role == 'admin'

    def __repr__(self) -> str:
        return f'<JWTUser {self.username} ({self.role})>'


def get_jwt_from_cookie() -> Optional[str]:
    """
    Extract JWT token from the eyrie_jwt cookie.

    Returns:
        The JWT token string, or None if not present.
    """
    return request.cookies.get(JWT_COOKIE_NAME)


def get_current_user() -> Optional[JWTUser]:
    """The user the login cookie was issued to, if it is valid and the account still exists and is active, else None.
    Cached in g for the request."""
    if not hasattr(g, '_current_user'):
        g._current_user = None
        g._api_user = None
        token = get_jwt_from_cookie()
        if token:
            try:
                user = user_from_token(token)
            except HTTPException as e:
                LOG.debug(f"Rejected login token: {e.detail}")
            else:
                g._api_user = user
                g._current_user = JWTUser(username=user['username'], role=user['role'],
                                          email=user.get('email', ''), user_id=str(user['_id']))
    return g._current_user


def api_user() -> dict:
    """The signed-in user's account, as the API's functions take it"""
    if not get_current_user():
        abort(401)
    return g._api_user


def jwt_required(func: Callable[..., Any]) -> Callable[..., Any]:
    """
    Decorator to require JWT authentication for view routes.

    Redirects to login page if no valid JWT token is present.
    """
    @wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        user = get_current_user()
        if user is None:
            # Store the original path to redirect back after login
            # Use full_path (not url) to get relative path, avoiding scheme mismatches
            return redirect(url_for('login.login', next=request.full_path))
        return func(*args, **kwargs)
    return wrapper


def admin_required(func: Callable[..., Any]) -> Callable[..., Any]:
    """
    Decorator to require admin role for view routes.

    First checks for authentication, then checks for admin role.
    Redirects to login if not authenticated, or to samples page if not admin.
    """
    @wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        user = get_current_user()
        if user is None:
            return redirect(url_for('login.login', next=request.full_path))
        if not user.is_admin:
            return redirect(url_for('samples.samples_page'))
        return func(*args, **kwargs)
    return wrapper


def set_jwt_cookie(response, token: str):
    """
    Set the JWT cookie on a response object.

    Args:
        response: Flask response object
        token: JWT token string

    Returns:
        The response object with cookie set
    """
    response.set_cookie(
        JWT_COOKIE_NAME,
        token,
        httponly=True,
        samesite='Lax',
        secure=settings.jwt_cookie_secure,
        path=settings.session_cookie_path
    )
    return response


def clear_jwt_cookie(response):
    """
    Clear the JWT cookie on a response object.

    Args:
        response: Flask response object

    Returns:
        The response object with cookie cleared
    """
    response.set_cookie(
        JWT_COOKIE_NAME,
        '',
        max_age=0,
        httponly=True,
        samesite='Lax',
        secure=settings.jwt_cookie_secure,
        path=settings.session_cookie_path
    )
    return response
