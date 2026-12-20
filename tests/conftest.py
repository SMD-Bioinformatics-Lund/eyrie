import os

import pytest
from pymongo import MongoClient

from eyrie.api.database.db import db_instance

TEST_MONGO_URI = os.getenv('EYRIE_TEST_MONGO_URI')


@pytest.fixture
def database(monkeypatch):
    """An empty eyrie database in the MongoDB at EYRIE_TEST_MONGO_URI, which the tests empty and fill: never point it
    at a MongoDB with data you want to keep"""
    if not TEST_MONGO_URI:
        pytest.skip('Set EYRIE_TEST_MONGO_URI to a throwaway MongoDB to run the page tests')
    MongoClient(TEST_MONGO_URI, directConnection=True).drop_database('eyrie')
    monkeypatch.setenv('MONGO_URI', TEST_MONGO_URI)
    reset = lambda: (db_instance.close(), hasattr(db_instance, '_initialized') and delattr(db_instance, '_initialized'))
    reset()
    yield db_instance
    reset()
