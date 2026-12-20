import base64
import json

import pytest
import requests

from eyrie.api.routes.auth import create_jwt_token
from eyrie.web.api_client import api
from eyrie.app import create_app
from eyrie.web.blueprints.sample import views


def encoded(part):
    return base64.urlsafe_b64encode(json.dumps(part).encode()).decode().rstrip('=')


MADE_UP_TOKEN = f"{encoded({'alg': 'none'})}.{encoded({'username': 'nobody'})}.signature"
TOKEN = create_jwt_token({'_id': '0' * 24, 'username': 'someone', 'role': 'user'})


@pytest.fixture
def backend(monkeypatch):
    """A backend that answers every request with the status code in the returned dict."""
    answer = {'status': 200}

    def get(url, **kwargs):
        response = requests.Response()
        response.status_code = answer['status']
        response._content = b'{}'
        return response

    monkeypatch.setattr(api, 'get', get)
    monkeypatch.setattr(views, 'serve_analysis_file', lambda path: f'contents of {path}')
    return answer


@pytest.fixture
def client(backend):
    client = create_app().test_client()
    client.set_cookie('eyrie_jwt', TOKEN)
    return client


def test_a_made_up_cookie_gets_the_login_page(client):
    client.set_cookie('eyrie_jwt', MADE_UP_TOKEN)
    for path in ('/samples', '/analysis-files/krona/s1.html'):
        response = client.get(path)
        assert response.status_code == 302
        assert '/login' in response.location


def test_analysis_files_need_a_login_the_backend_accepts(client, backend):
    assert client.get('/analysis-files/krona/s1.html').text == 'contents of krona/s1.html'

    backend['status'] = 401
    refused = client.get('/analysis-files/krona/s1.html')
    assert refused.status_code == 302
    assert refused.location.endswith('/login')


def test_the_trends_page_asks_the_web_app_for_its_data(client):
    page = client.get('/trends').text
    assert "TRENDS_API_URL = '/trends/data'" in page
    assert client.get('/trends/data').status_code == 200
