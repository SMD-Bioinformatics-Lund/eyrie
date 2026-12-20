"""The JSON API, served under /api for eyrie-popup, other clients and the pages' JavaScript."""

import os

from flask import Blueprint

from ..__version__ import __version__
from .http import HTTPException
from .routes import admin, auth, sample, samples, seqruns, system, trends

api = Blueprint('api', __name__, url_prefix='/api')
for module in (auth, admin, samples, sample, trends, seqruns, system):
    api.register_blueprint(module.bp)


@api.get('')
def api_root():
    return {
        "message": "Eyrie API",
        "version": __version__,
        "health": "/api/system/health",
        "endpoints": {
            "auth": "/api/auth",
            "samples": "/api/samples",
            "sample": "/api/sample",
            "admin": "/api/admin",
            "trends": "/api/trends",
            "seqruns": "/api/seqruns",
            "system": "/api/system"
        }
    }


@api.errorhandler(HTTPException)
def http_error(error: HTTPException):
    return {'detail': error.detail}, error.status_code


def health():
    return {
        'status': 'healthy',
        'service': 'eyrie',
        'environment': os.getenv('ENVIRONMENT', 'production'),
        'database_required': False
    }
