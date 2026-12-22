import pytest

from eyrie_app import eyrie
from eyrie_app.app import create_app
from eyrie_app.blueprints.login import views as login_views
from eyrie_app.blueprints.sample import views as sample_views
from test_login_required import MADE_UP_TOKEN


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(sample_views, 'get_current_user_from_backend', lambda: {})
    monkeypatch.setattr(sample_views, 'get_sample_from_backend', lambda sample_id: {'sample_id': sample_id})
    monkeypatch.setattr(login_views, 'get_auth_token', lambda username, password: {'token': MADE_UP_TOKEN})
    client = create_app().test_client()
    client.set_cookie('eyrie_jwt', MADE_UP_TOKEN)
    return client


def test_only_analysis_files_are_served(client, tmp_path, monkeypatch):
    (tmp_path / 'analysis-files' / 'krona').mkdir(parents=True)
    (tmp_path / 'analysis-files' / 'krona' / 's1.html').write_text('krona')
    (tmp_path / 'secret.txt').write_text('secret')
    monkeypatch.setattr(eyrie, 'ANALYSIS_FILES', str(tmp_path / 'analysis-files'))

    assert client.get('/analysis-files/krona/s1.html').text == 'krona'
    assert client.get('/analysis-files/./krona/s1.html').text == 'krona'
    for path in ('../secret.txt', 'krona/../../secret.txt', '%2e%2e/secret.txt', f'/{tmp_path}/secret.txt', 'krona', 'missing.html'):
        response = client.get(f'/analysis-files/{path}', follow_redirects=True)
        assert response.status_code == 404 and 'secret' not in response.text, path


def test_only_static_assets_are_served_without_login():
    client = create_app().test_client()
    assert client.get('/blueprints/samples/static/js/samples.js').status_code == 200
    for path in ('login/views.py', 'samples/static/../views.py', '%2e%2e/auth.py', 'admin/templates/users.html'):
        assert client.get(f'/blueprints/{path}').status_code == 404, path


@pytest.mark.parametrize('next_url, goes_to', [
    ('/sample/s1?return_to=/samples', '/sample/s1?return_to=/samples'),
    ('https://evil.example', '/samples'),
    ('//evil.example', '/samples'),
    ('/\\evil.example', '/samples'),
    ('/\t/evil.example', '/samples'),
    ('javascript:alert(1)', '/samples'),
])
def test_logging_in_only_redirects_within_eyrie(client, next_url, goes_to):
    client.get('/login', query_string={'next': next_url})
    assert client.post('/login', data={'username': 'a', 'password': 'a'}).location == goes_to


def test_the_link_back_from_a_sample_stays_within_eyrie(client):
    assert 'href="/seqruns/R1/samples"' in client.get('/sample/s1?return_to=/seqruns/R1/samples').text
    assert 'javascript:alert' not in client.get('/sample/s1?return_to=javascript:alert(1)//seqruns/').text
