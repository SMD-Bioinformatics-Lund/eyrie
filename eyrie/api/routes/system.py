from flask import Blueprint
import os
import sys
import platform

from eyrie.__version__ import __version__
from eyrie.api.routes.auth import admin_required

bp = Blueprint('system', __name__, url_prefix='/system')

@bp.get("/health")
def system_health_endpoint():
    """System health check"""
    return {
        'status': 'healthy',
        'service': 'eyrie',
        'environment': os.getenv('ENVIRONMENT', 'development'),
        'database_required': False
    }

@bp.get("/info")
def system_info():
    """System information"""
    return {
        "message": "Eyrie API",
        "version": __version__,
        "health": "/api/system/health",
        "api_endpoints": {
            "auth": "/api/auth",
            "samples": "/api/samples",
            "sample": "/api/sample",
            "admin": "/api/admin",
            "trends": "/api/trends",
        }
    }

@bp.get("/debug")
@admin_required
def debug_info(current_user: dict):
    """Debug information for troubleshooting (admin only)"""
    try:
        return {
            "status": "running",
            "service": "eyrie",
            "python_version": sys.version,
            "platform": platform.platform(),
            "environment_variables": {
                "ENVIRONMENT": os.getenv('ENVIRONMENT'),
                "MONGO_URI": os.getenv('MONGO_URI', 'not_set')[:50] + "..." if os.getenv('MONGO_URI') else "not_set",
                "PYTHONPATH": os.getenv('PYTHONPATH'),
            },
            "working_directory": os.getcwd(),
        }
    except Exception as e:
        return {"status": "error", "error": str(e)}

@bp.get("/test")
def simple_test():
    """Simple test endpoint to verify backend is alive"""
    return {"message": "Backend is alive", "status": "ok"}
