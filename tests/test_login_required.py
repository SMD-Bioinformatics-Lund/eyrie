import re

import pytest

from eyrie.app import create_app

OPEN = {
    '/api', '/api/auth/login', '/api/system/health', '/api/system/info', '/api/system/test',
}


@pytest.fixture
def app():
    return create_app()


def api_routes(app):
    for rule in app.url_map.iter_rules():
        if rule.endpoint.startswith('api.'):
            for method in rule.methods - {'HEAD', 'OPTIONS'}:
                yield method, rule.rule, re.sub(r'<(?:\w+:)?\w+>', 'x', rule.rule)


def test_every_api_route_except_login_and_status_needs_a_login(app):
    client = app.test_client()
    refused = {rule for method, rule, path in api_routes(app) if client.open(path, method=method).status_code == 401}
    every = {rule for _, rule, _ in api_routes(app)}
    assert every - refused == OPEN


def test_a_made_up_cookie_is_refused(app):
    client = app.test_client()
    client.set_cookie('eyrie_jwt', 'eyJhbGciOiJub25lIn0.eyJ1c2VyX2lkIjoiMSJ9.x')
    response = client.get('/api/samples')
    assert response.status_code == 401
    assert response.json == {'detail': 'Invalid token'}


def test_unknown_api_paths_answer_in_json(app):
    client = app.test_client()
    assert client.get('/api/nothing').json == {'detail': 'Not Found'}
    assert client.delete('/api/system/health').json == {'detail': 'Method Not Allowed'}
