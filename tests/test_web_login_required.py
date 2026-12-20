import base64
import json

import pytest

from eyrie.api.routes import auth
from eyrie.app import create_app
from eyrie.web.blueprints.sample import views


def encoded(part):
    return base64.urlsafe_b64encode(json.dumps(part).encode()).decode().rstrip('=')


USER_ID = '0' * 24
MADE_UP_TOKEN = f"{encoded({'alg': 'none'})}.{encoded({'user_id': USER_ID, 'username': 'nobody'})}.signature"
TOKEN = auth.create_jwt_token({'_id': USER_ID, 'username': 'someone', 'role': 'user'})


@pytest.fixture
def account(monkeypatch):
    """The account the token was issued to, as the database has it; None once it is deleted."""
    account = {'user': {'_id': USER_ID, 'username': 'someone', 'role': 'user', 'is_active': True}}
    monkeypatch.setattr(auth, 'find_user_by_id', lambda user_id: account['user'] if user_id == USER_ID else None)
    monkeypatch.setattr(views, 'serve_analysis_file', lambda path: f'contents of {path}')
    return account


@pytest.fixture
def client(account):
    client = create_app().test_client()
    client.set_cookie('eyrie_jwt', TOKEN)
    return client


def test_a_made_up_cookie_gets_the_login_page(client):
    client.set_cookie('eyrie_jwt', MADE_UP_TOKEN)
    for path in ('/samples', '/analysis-files/krona/s1.html'):
        response = client.get(path)
        assert response.status_code == 302
        assert '/login' in response.location


@pytest.mark.parametrize('change', [{'is_active': False}, None])
def test_analysis_files_need_an_active_account(client, account, change):
    assert client.get('/analysis-files/krona/s1.html').text == 'contents of krona/s1.html'

    account['user'] = {**account['user'], **change} if change else None
    refused = client.get('/analysis-files/krona/s1.html')
    assert refused.status_code == 302
    assert '/login' in refused.location


def test_the_trends_page_asks_the_web_app_for_its_data(client):
    page = client.get('/trends').text
    assert "TRENDS_API_URL = '/trends/data'" in page
