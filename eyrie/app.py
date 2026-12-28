from datetime import date, datetime

from bson import ObjectId
from flask import Flask, redirect, render_template, request, url_for, make_response
from flask.json.provider import DefaultJSONProvider
from pymongo.errors import ConnectionFailure

from .web.config import settings
from .web.auth import get_current_user, clear_jwt_cookie
from .__version__ import __version__
from .api import api, health
from .web.utils.sample_filters import url_with_args
from .web.utils.template_filters import (
    format_number_filter, format_bases_filter, format_quality_filter,
    format_length_filter, qc_badge_class_filter, format_date_filter,
    shannon_diversity_filter, dominant_species_filter, library_concentration_class_filter,
    qc_class_filter, read_stats_filter, seqrun_date_filter, compact_html_filter,
    initials_filter, reviewer_title_filter, qc_reviewer_filter, flag_reviewers_filter, current_flags_filter,
    comments_filter
)
from .web.blueprints.login.views import bp as login_bp
from .web.blueprints.sample.views import bp as sample_bp
from .web.blueprints.admin.views import bp as admin_bp
from .web.blueprints.samples.views import bp as samples_bp
from .web.blueprints.trends.views import trends_bp
from .web.blueprints.seqruns.views import bp as seqruns_bp


class JSONProvider(DefaultJSONProvider):
    """JSON as the API sent it on FastAPI: dates in ISO format, ObjectIds as strings, keys in their own order"""
    sort_keys = False
    ensure_ascii = False

    @staticmethod
    def default(obj):
        if isinstance(obj, (datetime, date)):
            return obj.isoformat()
        if isinstance(obj, ObjectId):
            return str(obj)
        return DefaultJSONProvider.default(obj)


def register_blueprints(app, base_path=None):
    """Register all Flask blueprints with optional base path"""
    # Register login blueprint
    app.register_blueprint(login_bp, url_prefix=base_path)

    # Register individual sample views blueprint
    app.register_blueprint(sample_bp, url_prefix=base_path)

    # Register admin blueprint
    app.register_blueprint(admin_bp, url_prefix=base_path)

    # Register samples blueprint
    app.register_blueprint(samples_bp, url_prefix=base_path)

    # Register trends blueprint
    app.register_blueprint(trends_bp, url_prefix=base_path)

    # Register sequencing runs blueprint
    app.register_blueprint(seqruns_bp, url_prefix=base_path)


def create_app():
    """Create and configure Flask application"""
    app = Flask('eyrie.web')
    app.json = JSONProvider(app)
    app.secret_key = settings.secret_key

    base_path = settings.external_base_path or ''
    if base_path:
        app.config['APPLICATION_ROOT'] = base_path
    app.config['SESSION_COOKIE_PATH'] = settings.session_cookie_path

    app.register_blueprint(api, url_prefix=f'{base_path}/api')
    if base_path:
        app.register_blueprint(api, url_prefix='/api', name='api_without_base_path')

    app.add_url_rule('/health', 'health', health)
    if base_path:
        app.add_url_rule(f'{base_path}/health', 'health_with_base_path', health)

    api_paths = ('/api/', f'{base_path}/api/') if base_path else ('/api/',)

    def is_api_request():
        return (request.path + '/').startswith(api_paths)

    @app.errorhandler(404)
    @app.errorhandler(405)
    def api_not_found(error):
        if is_api_request():
            return {'detail': error.name}, error.code
        return error

    @app.errorhandler(401)
    def unauthorized_error(error):
        """Redirect to login on 401 Unauthorized"""
        response = make_response(redirect(url_for('login.login')))
        clear_jwt_cookie(response)
        return response

    @app.errorhandler(ConnectionFailure)
    def database_unreachable(error):
        if is_api_request():
            raise error
        app.logger.error(f'Could not reach the database: {error}')
        return render_template('database_unreachable.html'), 503

    # Register Jinja template filters
    app.jinja_env.filters['format_number'] = format_number_filter
    app.jinja_env.filters['format_bases'] = format_bases_filter
    app.jinja_env.filters['format_quality'] = format_quality_filter
    app.jinja_env.filters['format_length'] = format_length_filter
    app.jinja_env.filters['qc_badge_class'] = qc_badge_class_filter
    app.jinja_env.filters['format_date'] = format_date_filter
    app.jinja_env.filters['initials'] = initials_filter
    app.jinja_env.filters['reviewer_title'] = reviewer_title_filter
    app.jinja_env.filters['qc_reviewer'] = qc_reviewer_filter
    app.jinja_env.filters['flag_reviewers'] = flag_reviewers_filter
    app.jinja_env.filters['shannon_diversity'] = shannon_diversity_filter
    app.jinja_env.filters['dominant_species'] = dominant_species_filter
    app.jinja_env.filters['library_concentration_class'] = library_concentration_class_filter
    app.jinja_env.filters['qc_class'] = qc_class_filter
    app.jinja_env.filters['read_stats'] = read_stats_filter
    app.jinja_env.filters['seqrun_date'] = seqrun_date_filter
    app.jinja_env.filters['compact_html'] = compact_html_filter
    app.jinja_env.filters['current_flags'] = current_flags_filter
    app.jinja_env.filters['comments'] = comments_filter
    app.jinja_env.globals['url_with_args'] = url_with_args

    # Add template context processor for version information
    @app.context_processor
    def inject_version():
        return {
            'app_version': __version__,
            'app_name': 'Eyrie'
        }

    # Add template context processor for current user (JWT-based auth)
    @app.context_processor
    def inject_current_user():
        return {'current_user': get_current_user()}

    # Register all blueprints
    register_blueprints(app, settings.external_base_path)

    return app

if __name__ == "__main__":
    # For development only - use wsgi.py for production
    app = create_app()
    app.run(host="0.0.0.0", port=5000, debug=settings.debug)
