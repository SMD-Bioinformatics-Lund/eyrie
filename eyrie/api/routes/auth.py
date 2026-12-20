import os
import jwt
from datetime import datetime, timedelta
from functools import wraps

from flask import Blueprint, request
from pymongo.errors import DuplicateKeyError
from werkzeug.security import check_password_hash, generate_password_hash

from ..http import HTTPException, body
from ..models.auth import LoginRequest, UserCreate
from ..database.user_operations import find_user, find_user_by_id
from ..database.utils import get_db_connection

bp = Blueprint('auth', __name__, url_prefix='/auth')

JWT_COOKIE_NAME = 'eyrie_jwt'

JWT_SECRET = os.getenv('JWT_SECRET', 'your-secret-key-change-in-production')
JWT_ALGORITHM = 'HS256'
JWT_EXPIRATION_HOURS = int(os.getenv('JWT_EXPIRATION_HOURS', '24'))

def create_jwt_token(user_data: dict) -> str:
    """Create JWT token for authenticated user"""
    payload = {
        'user_id': str(user_data['_id']),
        'username': user_data['username'],
        'role': user_data['role'],
        'exp': datetime.utcnow() + timedelta(hours=JWT_EXPIRATION_HOURS)
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)

def verify_jwt_token(token: str) -> dict:
    """Verify and decode JWT token"""
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        return payload
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=401,
            detail="Token has expired"
        )
    except (jwt.InvalidTokenError, jwt.DecodeError, jwt.ExpiredSignatureError):
        raise HTTPException(
            status_code=401,
            detail="Invalid token"
        )

def request_token() -> str:
    """The token from an `Authorization: Bearer` header (eyrie-popup), or else from the login cookie (pages)."""
    scheme, _, token = request.headers.get('Authorization', '').partition(' ')
    if scheme.lower() == 'bearer' and token:
        return token
    token = request.cookies.get(JWT_COOKIE_NAME)
    if token:
        return token
    raise HTTPException(status_code=401, detail="Not authenticated")


def user_from_token(token: str) -> dict:
    """The active user the token was issued to"""
    payload = verify_jwt_token(token)

    user = find_user_by_id(payload['user_id'])
    if not user:
        raise HTTPException(
            status_code=401,
            detail="User not found"
        )

    if not user.get('is_active', True):
        raise HTTPException(
            status_code=401,
            detail="User account is disabled"
        )

    return user


def get_current_user() -> dict:
    """The authenticated user of this request"""
    return user_from_token(request_token())


ADMIN = (('admin',), "Admin privileges required")
UPLOADER = (('admin', 'uploader'), "Insufficient permissions. Admin or uploader role required.")


def require(current_user: dict, role) -> None:
    """A 403 unless the user has one of the roles in role, ADMIN or UPLOADER"""
    roles, detail = role
    if current_user['role'] not in roles:
        raise HTTPException(status_code=403, detail=detail)


def _requires(role=None):
    def decorator(route):
        @wraps(route)
        def wrapper(*args, **kwargs):
            current_user = get_current_user()
            if role:
                require(current_user, role)
            return route(*args, current_user=current_user, **kwargs)
        return wrapper
    return decorator


login_required = _requires()
uploader_required = _requires(UPLOADER)
admin_required = _requires(ADMIN)

def log_in(login_data: LoginRequest):
    """Authenticate user and return JWT token"""
    user = find_user({'username': login_data.username})

    if not user:
        raise HTTPException(
            status_code=401,
            detail="Invalid username or password"
        )

    if not check_password_hash(user['password_hash'], login_data.password):
        raise HTTPException(
            status_code=401,
            detail="Invalid username or password"
        )

    if not user.get('is_active', True):
        raise HTTPException(
            status_code=401,
            detail="User account is disabled"
        )

    token = create_jwt_token(user)

    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "username": user['username'],
            "role": user['role'],
            "email": user.get('email', '')
        }
    }


@bp.post("/login")
def login():
    login_data = body(LoginRequest)
    return log_in(login_data)


def profile(current_user: dict):
    """Get current user profile"""
    return {
        "username": current_user['username'],
        "email": current_user.get('email', ''),
        "role": current_user['role'],
        "created_date": current_user.get('created_date'),
        "is_active": current_user.get('is_active', True)
    }


@bp.get("/current-user")
@login_required
def get_user_profile(current_user: dict):
    return profile(current_user)


@bp.post("/create-uploader")
@admin_required
def create_uploader_user(current_user: dict):
    """Create a new uploader user (admin only)"""
    user_data = body(UserCreate)
    if find_user({'username': user_data.username}):
        raise HTTPException(
            status_code=400,
            detail="Username already exists"
        )

    with get_db_connection() as db:
        new_user = {
            'username': user_data.username,
            'email': user_data.email,
            'password_hash': generate_password_hash(user_data.password),
            'role': user_data.role if user_data.role in ['admin', 'uploader', 'user'] else 'user',
            'created_date': datetime.now(),
            'is_active': True
        }

        try:
            result = db.users.insert_one(new_user)
        except DuplicateKeyError:
            raise HTTPException(
                status_code=400,
                detail="Username already exists"
            )

        return {
            "message": f"User '{user_data.username}' created successfully",
            "user_id": str(result.inserted_id),
            "role": new_user['role']
        }
