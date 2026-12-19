import base64
import json

import pytest
import requests

from eyrie_app import eyrie
from eyrie_app.app import create_app
from eyrie_app.blueprints.sample import views


def encoded(part):
    return base64.urlsafe_b64encode(json.dumps(part).encode()).decode().rstrip('=')


MADE_UP_TOKEN = f"{encoded({'alg': 'none'})}.{encoded({'username': 'nobody'})}.signature"


@pytest.fixture
def backend(monkeypatch):
    """A backend that answers every request with the status code in the returned dict."""
    answer = {'status': 200}

    def get(url, **kwargs):
        response = requests.Response()
        response.status_code = answer['status']
        response._content = b'{}'
        return response

    monkeypatch.setattr(eyrie.requests, 'get', get)
    monkeypatch.setattr(views, 'serve_analysis_file', lambda path: f'contents of {path}')
    return answer


@pytest.fixture
def client(backend):
    client = create_app().test_client()
    client.set_cookie('eyrie_jwt', MADE_UP_TOKEN)
    return client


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
