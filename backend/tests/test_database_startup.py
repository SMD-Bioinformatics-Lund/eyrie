import asyncio
from types import SimpleNamespace

import pytest

from eyrie_api.database import async_db, async_sample_operations, utils


@pytest.fixture
def mongo(monkeypatch):
    """A database whose server answers pings slowly, or not at all while down."""
    state = SimpleNamespace(down=False, conversions=0, conversion_fails=False)

    async def ping(_):
        await asyncio.sleep(0.01)
        if state.down:
            raise ConnectionError('server down')

    async def migrate_comments(_):
        await asyncio.sleep(0.01)
        if state.conversion_fails:
            raise ConnectionError('lost connection')
        state.conversions += 1
        return 1

    async def user_exists():
        return None

    collections = dict.fromkeys(('users', 'samples', 'seqruns', 'settings', 'run_classification_settings'), 'collection')
    client = SimpleNamespace(admin=SimpleNamespace(command=ping), eyrie=SimpleNamespace(**collections))
    monkeypatch.setattr(async_db, 'AsyncMongoClient', lambda *args, **kwargs: client)
    monkeypatch.setattr(async_sample_operations, 'migrate_comments', migrate_comments)
    monkeypatch.setattr(utils, '_init_default_user_lazy', user_exists)
    monkeypatch.setattr(utils, 'db_instance', async_db.AsyncMongoDatabase())
    monkeypatch.setattr(utils, '_initialisation_lock', asyncio.Lock())
    return state


async def test_first_requests_at_once_wait_for_one_conversion(mongo):
    databases = await asyncio.gather(*(utils.get_database() for _ in range(5)))
    assert [db.samples for db in databases] == ['collection'] * 5
    assert mongo.conversions == 1


async def test_database_is_usable_once_the_server_is_up(mongo):
    mongo.down = True
    with pytest.raises(ConnectionError):
        await utils.get_database()
    mongo.down = False
    assert (await utils.get_database()).samples == 'collection'
    assert mongo.conversions == 1


async def test_failed_conversion_is_retried(mongo):
    mongo.conversion_fails = True
    with pytest.raises(ConnectionError):
        await utils.get_database()
    mongo.conversion_fails = False
    await utils.get_database()
    assert mongo.conversions == 1
