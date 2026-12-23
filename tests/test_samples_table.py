import pytest

from eyrie.app import create_app
from eyrie.web.blueprints.samples import views as samples_views
from eyrie.web.blueprints.seqruns import views as seqruns_views
from test_web_login_required import TOKEN


SAMPLES = [
    {'sample_id': 's1', 'sample_name': 'With metadata', 'sequencing_run_id': 'R1', 'metadata': {'category': 'production', 'material': 'Tissue'}},
    {'sample_id': 's2', 'sample_name': 'Without metadata', 'sequencing_run_id': 'R1'},
    {'sample_id': 's3', 'sample_name': 'Empty metadata', 'sequencing_run_id': 'R1', 'metadata': None},
]


@pytest.mark.parametrize('path', ['/samples', '/seqruns/R1/samples'])
def test_samples_without_metadata_are_listed_with_the_others(monkeypatch, path):
    for views in (samples_views, seqruns_views):
        monkeypatch.setattr(views, 'get_samples_from_backend', lambda *args, **kwargs: SAMPLES)
    client = create_app().test_client()
    client.set_cookie('eyrie_jwt', TOKEN)

    page = client.get(path).text

    assert all(sample['sample_name'] in page for sample in SAMPLES)
    assert 'Tissue' in page
    assert 'No samples found' not in page
