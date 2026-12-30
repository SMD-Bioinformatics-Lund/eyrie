import pytest
from pymongo.errors import ServerSelectionTimeoutError

from eyrie.app import create_app
from eyrie.web import data

RUN = '261201_run'
HITS = [{'species': 'Escherichia coli', 'abundance': 0.7}, {'species': 'Salinibacter ruber', 'abundance': 0.3}]


def upload(sample_id, **fields):
    return {'sample_id': sample_id, 'sample_name': sample_id, 'sequencing_run_id': RUN, 'lims_id': f'LIMS_{sample_id}',
            'taxonomic_data': {'hits': HITS}, 'metadata': {'sample_type': 'sample'}, **fields}


@pytest.fixture
def app(database):
    return create_app()


def log_in(app, username, password):
    client = app.test_client()
    response = client.post('/login', data={'username': username, 'password': password})
    assert response.status_code == 302 and 'eyrie_jwt' in response.headers.get('Set-Cookie', '')
    return client


@pytest.fixture
def admin(app):
    client = log_in(app, 'admin', 'admin')
    for sample_id, fields in (('s1', {}), ('s2', {}), ('nc1', {'metadata': {'sample_type': 'negative control'}})):
        assert client.put(f'/api/sample/{sample_id}', json=upload(sample_id, **fields)).status_code == 200
    return client


@pytest.fixture
def user(app, admin):
    new = {'username': 'reviewer', 'email': 'reviewer@example.com', 'password': 'secret', 'role': 'user'}
    assert admin.post('/admin/users/new', data=new).status_code == 302
    return log_in(app, 'reviewer', 'secret')


def test_a_wrong_password_shows_the_login_page_again(app):
    response = app.test_client().post('/login', data={'username': 'admin', 'password': 'wrong'}, follow_redirects=True)
    assert 'Invalid username or password' in response.text


@pytest.mark.parametrize('path', [
    '/samples', '/seqruns', f'/seqruns/{RUN}/samples', f'/seqruns/{RUN}/information', f'/seqruns/{RUN}/quality-control',
    '/sample/s1', '/sample/s1/classification', '/sample/s1/nanoplot', '/trends', '/admin/users',
    '/admin/settings/spike-species',
])
def test_pages_load(admin, path):
    response = admin.get(path)
    assert response.status_code == 200, response.text[:500]


@pytest.mark.parametrize('path', ['/login', '/samples', '/sample/s1', '/seqruns', '/trends', '/admin/users'])
def test_pages_say_when_the_database_cannot_be_reached(admin, database, monkeypatch, path):
    def unreachable():
        raise ServerSelectionTimeoutError('no server')

    with monkeypatch.context() as patch:
        patch.setattr(database, 'ensure_connected', unreachable)
        response = admin.get(path)
    assert response.status_code == 503 and "The database can't be reached" in response.text
    assert admin.get(path).status_code == 200


def test_the_samples_page_lists_the_samples(admin):
    page = admin.get('/samples').text
    assert all(f'LIMS_{sample_id}' in page for sample_id in ('s1', 's2', 'nc1'))


@pytest.mark.parametrize('path', ['/samples', f'/seqruns/{RUN}/samples'])
def test_a_sample_without_metadata_is_listed_with_the_others(admin, path):
    assert admin.put('/api/sample/bare', json=upload('bare', metadata=None)).status_code == 200
    assert 'metadata' not in admin.get('/api/sample/bare').json
    page = admin.get(path).text
    assert all(f'LIMS_{sample_id}' in page for sample_id in ('s1', 's2', 'nc1', 'bare'))


@pytest.mark.parametrize('page', ['', '/classification'])
def test_a_sample_that_does_not_exist(admin, page):
    response = admin.get(f'/sample/missing{page}')
    assert response.status_code == 200 and 'Sample missing could not be loaded' in response.text


@pytest.mark.parametrize('body', [b'{', b'[' * 100000, b'{"a": "\xff"}'])
def test_a_body_that_is_not_json(admin, body):
    assert admin.put('/api/sample/s1/qc', data=body, content_type='application/json').status_code == 422


def test_the_run_page_has_the_run(admin):
    assert RUN in admin.get('/seqruns').text
    assert 'LIMS_s1' in admin.get(f'/seqruns/{RUN}/samples').text


def test_qc_and_comments_are_saved_with_who_made_them(user, admin):
    assert user.post('/sample/s1/qc', data={'status': 'failed', 'comment': 'contaminated'}).status_code == 302
    assert user.post('/sample/s1/comments', data={'type': 'general', 'comment': 'looked again'}).status_code == 302
    sample = admin.get('/api/sample/s1').json
    assert sample['qc'] == 'failed'
    assert [(c['type'], c['comment'], c['user']) for c in sample['comments']] == [
        ('qc', 'contaminated', 'reviewer'), ('general', 'looked again', 'reviewer')]


def test_species_flags(user, admin):
    user.post('/sample/s1/species-flags', data={'action': 'contaminant', 'species': ['Salinibacter ruber']})
    assert admin.get('/api/sample/s1').json['flagged_contaminants'] == ['Salinibacter ruber']
    user.post('/sample/s1/species-flags', data={'action': 'top_hit', 'species': ['Salinibacter ruber', 'Escherichia coli']})
    sample = admin.get('/api/sample/s1').json
    assert (sample['flagged_contaminants'], sample['flagged_top_hits']) == ([], ['Escherichia coli', 'Salinibacter ruber'])
    user.post('/sample/s1/species-flags', data={'action': 'clear', 'species': ['Salinibacter ruber']})
    assert admin.get('/api/sample/s1').json['flagged_top_hits'] == ['Escherichia coli']
    assert 'Sample+not+found' in user.post('/sample/missing/species-flags', data={'action': 'clear', 'species': ['x']}).location


def test_setting_qc_of_several_samples(user, admin):
    response = user.post('/samples/qc', data={'qc': 'passed', 'sample_ids': ['s1', 's2', 'missing']})
    assert 'QC+set+to+passed+for+2+samples' in response.location and 'missing' in response.location
    assert admin.get('/api/sample/s2').json['qc'] == 'passed'


def test_only_admins_change_categories_and_run_settings(user, admin):
    assert user.post('/samples/category', data={'category': 'clinical', 'sample_ids': ['s1']}).status_code == 403
    for path in ('/admin/users', '/admin/settings/spike-species'):
        assert '/samples' in user.get(path).location
    assert user.post(f'/seqruns/{RUN}/spike-settings/apply').location.endswith('/samples')


def test_export(admin):
    response = admin.post('/samples/export', data={'sample_ids': ['s1'], 'id_field': 'lims_id'})
    assert response.text.splitlines()[1].startswith('LIMS_s1\tqc_status\tunprocessed')


def test_flagging_a_contaminant_across_the_run(admin):
    assert 'Flag as Contaminant' in admin.get(f'/seqruns/{RUN}/quality-control').text
    response = admin.post(f'/seqruns/{RUN}/flag-contamination', data={'species_name': 'Salinibacter ruber'}, follow_redirects=True)
    assert 'in 3 sample(s)' in response.text
    assert admin.get('/api/sample/s2').json['flagged_contaminants'] == ['Salinibacter ruber']


def test_only_uploaders_and_admins_change_a_whole_run(user, admin):
    run = {'sequencing_run_id': RUN, 'pipeline_software': 'trana'}
    flag = {'species_name': 'Salinibacter ruber'}
    assert 'Flag as Contaminant' not in user.get(f'/seqruns/{RUN}/quality-control').text
    assert 'Insufficient permissions' in user.post(f'/seqruns/{RUN}/flag-contamination', data=flag, follow_redirects=True).text
    assert user.post(f'/api/seqruns/{RUN}/flag-contamination', json=flag).status_code == 403
    assert user.put(f'/api/seqruns/{RUN}', json=run).status_code == 403
    assert not admin.get('/api/sample/s1').json.get('flagged_contaminants')

    reviewer = next(u['_id'] for u in admin.get('/api/admin/users').json if u['username'] == 'reviewer')
    admin.post(f'/admin/users/{reviewer}/edit', data={'email': 'reviewer@example.com', 'role': 'uploader', 'is_active': 'on'})
    assert user.put(f'/api/seqruns/{RUN}', json=run).status_code == 200
    assert user.post(f'/api/seqruns/{RUN}/flag-contamination', json=flag).json['flagged_samples'] == 3


def test_a_link_cannot_flag_a_contaminant(admin):
    for path in (f'/seqruns/{RUN}/flag-contamination', f'/api/seqruns/{RUN}/flag-contamination'):
        assert admin.get(f'{path}?species_name=Salinibacter ruber').status_code == 405
    assert not admin.get('/api/sample/s1').json.get('flagged_contaminants')


def test_spike_settings(admin):
    admin.post('/admin/settings/spike-species/add', data={'species': 'Salinibacter ruber'})
    admin.post('/admin/settings/spike-species/normaliser', data={'species': ['Salinibacter ruber']})
    admin.post('/admin/settings/spike-species/thresholds', data={'enrichment_fold': '20', 'low_abundance_percent': '1'})
    settings = admin.get('/api/admin/settings/spike-species').json
    assert 'Salinibacter ruber' in settings['species'] and settings['normaliser'] == 'Salinibacter ruber'
    assert 'Applied the current spike settings' in admin.post(
        f'/seqruns/{RUN}/spike-settings/apply', follow_redirects=True).text


def test_managing_users(admin, user):
    users = {u['username']: u for u in admin.get('/api/admin/users').json}
    reviewer = users['reviewer']['_id']
    assert admin.post(f'/admin/users/{reviewer}/edit', data={'email': 'r@example.com', 'role': 'uploader'}).status_code == 302
    assert admin.post('/admin/users/new', data={'username': 'reviewer', 'email': 'x@example.com', 'password': 'x'},
                      follow_redirects=True).text.count('Username already exists') == 1
    assert 'Deleted 1 user' in admin.post('/admin/users/delete', data={'user_ids': [reviewer]}, follow_redirects=True).text


def test_a_disabled_or_deleted_account_is_logged_out(app, admin, user):
    reviewer = next(u['_id'] for u in admin.get('/api/admin/users').json if u['username'] == 'reviewer')
    admin.post('/admin/users/deactivate', data={'user_ids': [reviewer]})
    assert '/login' in user.get('/samples').location
    assert user.get('/api/samples').status_code == 401


def test_trends_data(admin):
    data = admin.get('/trends/data?category=sequencing_run_id&metric=number_of_samples').json
    assert data['metadata']['total_samples'] == 3
    assert admin.get('/trends/data?metric=number_of_samples').status_code == 422


def test_trends_of_the_last_days(admin):
    response = admin.get('/trends/data?category=material&metric=number_of_reads&time_range=30')
    assert response.json['metadata']['total_samples'] == 3


def test_only_analysis_files_are_served(admin, app, tmp_path, monkeypatch):
    (tmp_path / 'analysis-files').mkdir()
    (tmp_path / 'analysis-files' / 'krona.html').write_text('krona')
    (tmp_path / 'secret.txt').write_text('secret')
    monkeypatch.setattr(data, 'ANALYSIS_FILES', str(tmp_path / 'analysis-files'))
    assert admin.get('/analysis-files/krona.html').text == 'krona'
    assert '/login' in app.test_client().get('/analysis-files/krona.html').location
    for path in ('../secret.txt', 'x/../../secret.txt', '%2e%2e/secret.txt', f'/{tmp_path}/secret.txt', 'missing.html', ''):
        response = admin.get(f'/analysis-files/{path}', follow_redirects=True)
        assert response.status_code == 404 and 'secret' not in response.text, path


def test_only_static_assets_are_served_without_login(app):
    client = app.test_client()
    assert client.get('/blueprints/samples/static/js/samples.js').status_code == 200
    for path in ('login/views.py', 'samples/static/../views.py', '%2e%2e/auth.py', 'admin/templates/users.html'):
        assert client.get(f'/blueprints/{path}').status_code == 404, path


@pytest.mark.parametrize('next_url, goes_to', [
    ('/sample/s1?return_to=/seqruns/a b/samples', '/sample/s1'), ('https://evil.example', '/samples'), ('//evil.example', '/samples'),
    ('/\\evil.example', '/samples'), ('/\t/evil.example', '/samples'), ('javascript:alert(1)', '/samples'),
])
def test_logging_in_only_redirects_within_eyrie(app, next_url, goes_to):
    client = app.test_client()
    client.get('/login', query_string={'next': next_url})
    assert client.post('/login', data={'username': 'admin', 'password': 'admin'}).location.startswith(goes_to)


def test_the_link_back_from_a_sample_stays_within_eyrie(admin):
    assert f'href="/seqruns/{RUN}/samples"' in admin.get(f'/sample/s1?return_to=/seqruns/{RUN}/samples').text
    assert 'javascript:alert' not in admin.get('/sample/s1?return_to=javascript:alert(1)//seqruns/').text
