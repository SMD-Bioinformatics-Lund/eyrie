"""WSGI entry point for gunicorn"""

import logging
import os

from .app import create_app

app = create_app()

if "gunicorn" in os.environ.get("SERVER_SOFTWARE", ""):
    gunicorn_logger = logging.getLogger("gunicorn.error")
    app.logger.handlers = gunicorn_logger.handlers
    app.logger.setLevel(gunicorn_logger.level)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=os.environ.get('ENVIRONMENT', 'production') != 'production', use_reloader=False)
