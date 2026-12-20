"""Database utility functions for MongoDB operations."""

import logging
import threading
from contextlib import contextmanager
from typing import Iterator

from pymongo.errors import DuplicateKeyError, OperationFailure

from .db import MongoDatabase, db_instance

LOG = logging.getLogger(__name__)

_initialisation_lock = threading.Lock()

UNIQUE_KEYS = {'users': 'username', 'samples': 'sample_id', 'seqruns': 'sequencing_run_id'}


def get_database() -> MongoDatabase:
    """Get the database instance, ensuring it's connected and initialized."""
    db_instance.ensure_connected()

    if not hasattr(db_instance, '_initialized'):
        with _initialisation_lock:
            if not hasattr(db_instance, '_initialized'):
                _initialise(db_instance)

    return db_instance


def _initialise(db: MongoDatabase) -> None:
    """Create the unique indexes and the default user, and convert old comments. A failed conversion is retried on the
    next request."""
    _create_unique_indexes(db)
    try:
        _init_default_user_lazy()
    except Exception as e:
        LOG.warning(f"Failed to initialize default user: {e}")
    from .sample_operations import migrate_comments
    migrated = migrate_comments(db)
    if migrated:
        LOG.info(f"Converted the comments of {migrated} samples to a list")
    db._initialized = True


def _create_unique_indexes(db: MongoDatabase) -> None:
    """Have MongoDB refuse a second document with the same ID, also when both are sent at the same moment."""
    for collection, key in UNIQUE_KEYS.items():
        try:
            getattr(db, collection).create_index(key, unique=True)
        except OperationFailure as e:
            LOG.error(f"Could not make {key} unique in {collection}, probably because it has duplicates: {e}")


@contextmanager
def get_db_connection() -> Iterator[MongoDatabase]:
    """
    Context manager for database connections.

    Usage:
        with get_db_connection() as db:
            result = db.users.find_one({"username": "admin"})
    """
    try:
        db = get_database()
        yield db
    except Exception as e:
        LOG.error(f"Database operation failed: {e}")
        raise


def _init_default_user_lazy() -> None:
    """Initialize default admin user if none exists (internal lazy version)."""
    try:
        db_instance.ensure_connected()
        user_count = db_instance.users.count_documents({})

        if user_count == 0:
            from datetime import datetime
            from werkzeug.security import generate_password_hash

            admin_user = {
                'username': 'admin',
                'email': 'admin@example.com',
                'password_hash': generate_password_hash('admin'),
                'role': 'admin',
                'created_date': datetime.now(),
                'is_active': True
            }

            try:
                db_instance.users.insert_one(admin_user)
                LOG.info("Default admin user created lazily: admin/admin")
            except DuplicateKeyError:
                LOG.info("Default admin user was just created by another worker")
        else:
            LOG.info("Default admin user already exists, skipping creation")

    except Exception as e:
        LOG.error(f"Failed to initialize default user: {e}")
        raise


def init_default_user() -> None:
    """Initialize default admin user if none exists (public interface)."""
    try:
        with get_db_connection() as db:
            user_count = db.users.count_documents({})

            if user_count == 0:
                from datetime import datetime
                from werkzeug.security import generate_password_hash

                admin_user = {
                    'username': 'admin',
                    'email': 'admin@example.com',
                    'password_hash': generate_password_hash('admin'),
                    'role': 'admin',
                    'created_date': datetime.now(),
                    'is_active': True
                }

                db.users.insert_one(admin_user)
                LOG.info("Default admin user created: admin/admin")
            else:
                LOG.info("Default admin user already exists, skipping creation")

    except Exception as e:
        LOG.error(f"Failed to initialize default user: {e}")
        raise


def close_database() -> None:
    """Close the database connection."""
    db_instance.close()

