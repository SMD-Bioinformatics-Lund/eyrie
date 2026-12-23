import threading
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest

from eyrie.api.database import db, sample_operations, utils


@pytest.fixture
def mongo(monkeypatch):
    """A database whose server answers pings slowly, or not at all while down."""
    state = SimpleNamespace(down=False, conversions=0, conversion_fails=False)

    def ping(_):
        time.sleep(0.01)
        if state.down:
            raise ConnectionError('server down')

    def migrate_comments(_):
        time.sleep(0.01)
        if state.conversion_fails:
            raise ConnectionError('lost connection')
        state.conversions += 1
        return 1

    def user_exists():
        return None

    collections = dict.fromkeys(('users', 'samples', 'seqruns', 'settings', 'run_classification_settings'), 'collection')
    client = SimpleNamespace(admin=SimpleNamespace(command=ping), eyrie=SimpleNamespace(**collections), close=lambda: None)
    monkeypatch.setattr(db, 'MongoClient', lambda *args, **kwargs: client)
    monkeypatch.setattr(sample_operations, 'migrate_comments', migrate_comments)
    monkeypatch.setattr(utils, '_create_unique_indexes', lambda _: None)
    monkeypatch.setattr(utils, '_init_default_user_lazy', user_exists)
    monkeypatch.setattr(utils, 'db_instance', db.MongoDatabase())
    monkeypatch.setattr(utils, '_initialisation_lock', threading.Lock())
    return state


def test_first_requests_at_once_wait_for_one_conversion(mongo):
    with ThreadPoolExecutor(5) as pool:
        databases = list(pool.map(lambda _: utils.get_database(), range(5)))
    assert [database.samples for database in databases] == ['collection'] * 5
    assert mongo.conversions == 1


def test_database_is_usable_once_the_server_is_up(mongo):
    mongo.down = True
    with pytest.raises(ConnectionError):
        utils.get_database()
    mongo.down = False
    assert utils.get_database().samples == 'collection'
    assert mongo.conversions == 1


def test_failed_conversion_is_retried(mongo):
    mongo.conversion_fails = True
    with pytest.raises(ConnectionError):
        utils.get_database()
    mongo.conversion_fails = False
    utils.get_database()
    assert mongo.conversions == 1
