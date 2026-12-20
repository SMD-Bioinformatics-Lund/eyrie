"""MongoDB database connection."""

import logging
import os
import threading
from typing import Optional

from pymongo import MongoClient
from pymongo.collection import Collection
from pymongo.database import Database

LOG = logging.getLogger(__name__)


class MongoDatabase:
    """Container for the database connection and collections."""

    def __init__(self) -> None:
        self._connect_lock = threading.Lock()
        self.client: Optional[MongoClient] = None
        self.db: Optional[Database] = None
        self.users: Optional[Collection] = None
        self.samples: Optional[Collection] = None
        self.seqruns: Optional[Collection] = None
        self.settings: Optional[Collection] = None
        self.run_classification_settings: Optional[Collection] = None

    def connect(self) -> None:
        """Connect, check the connection with a ping and set up the collections."""
        if self.client is not None:
            return
        mongo_uri = os.getenv('MONGO_URI', 'mongodb://mongodb:27017/eyrie')
        client = MongoClient(
            mongo_uri,
            serverSelectionTimeoutMS=5000,
            connectTimeoutMS=5000,
            socketTimeoutMS=5000,
            directConnection=True,
        )
        try:
            client.admin.command('ping')
        except Exception as e:
            LOG.error(f"Could not connect to MongoDB: {type(e).__name__}: {e}")
            client.close()
            raise
        self.db = client.eyrie
        self.users = self.db.users
        self.samples = self.db.samples
        self.seqruns = self.db.seqruns
        self.settings = self.db.settings
        self.run_classification_settings = self.db.run_classification_settings
        self.client = client
        LOG.info("Connected to MongoDB")

    def close(self) -> None:
        """Close the database connection."""
        if self.client:
            LOG.info("Closing MongoDB connection")
            self.client.close()
            self.client = None
            self.db = None
            self.users = None
            self.samples = None
            self.seqruns = None
            self.settings = None
            self.run_classification_settings = None

    def ensure_connected(self) -> None:
        """Connect if not connected yet."""
        with self._connect_lock:
            if self.client is None:
                self.connect()


db_instance = MongoDatabase()
