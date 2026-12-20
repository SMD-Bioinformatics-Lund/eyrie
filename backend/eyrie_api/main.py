import logging
import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from eyrie_api.__version__ import __version__
from eyrie_api.config.settings import (
    APP_TITLE, APP_HOST, APP_PORT,
    CORS_ORIGINS, CORS_CREDENTIALS, CORS_METHODS, CORS_HEADERS
)
from eyrie_api.database.utils import close_database
from eyrie_api.routes import admin, samples, sample, frontend, auth, trends, seqruns

logger = logging.getLogger(__name__)

app = FastAPI(title=APP_TITLE)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=CORS_CREDENTIALS,
    allow_methods=CORS_METHODS,
    allow_headers=CORS_HEADERS,
)

@app.on_event("shutdown")
def shutdown_event():
    """Clean up database connections on shutdown"""
    try:
        logger.info("Closing database connections...")
        close_database()
        logger.info("Application shutdown completed successfully")
    except Exception as e:
        logger.error(f"Error during shutdown: {e}")

@app.get("/")
def root():
    """Root endpoint - redirect to API documentation"""
    return {
        "message": "Eyrie Backend",
        "version": __version__,
        "api": "/api",
        "documentation": "/docs",
        "health": "/api/system/health"
    }

@app.get("/api")
def api_root_no_slash():
    """API root endpoint without trailing slash"""
    return {
        "message": "Eyrie API",
        "version": __version__,
        "documentation": "/docs",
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


app.include_router(auth.router, prefix="/api")
app.include_router(admin.router, prefix="/api")
app.include_router(samples.router, prefix="/api")
app.include_router(sample.router, prefix="/api")
app.include_router(trends.router, prefix="/api")
app.include_router(seqruns.router, prefix="/api")
app.include_router(frontend.system_router, prefix="/api")

@app.get("/health", operation_id="root_health_check")
def root_health_check():
    """Legacy health check endpoint"""
    return {
        'status': 'healthy',
        'service': 'eyrie-backend',
        'environment': os.getenv('ENVIRONMENT', 'production'),
        'database_required': False
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=APP_HOST, port=APP_PORT)
