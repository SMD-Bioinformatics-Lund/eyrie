from datetime import datetime

import pytest
from pydantic import ValidationError

from eyrie_api.database.async_sample_operations import flag_changes, new_sample, reupload_update
from eyrie_api.models.samples import SampleUpdate
from eyrie_api.utils.comments import normalised_comments

UPLOADER = {'username': 'uploader', 'full_name': 'Ada Uploader'}
HITS = {'hits': [{'species': 'Escherichia coli', 'abundance': 70.0}, {'species': 'Salinibacter ruber', 'abundance': 30.0}]}
EXISTING = {
    'sample_id': 's1', 'lims_id': 'LIMS_s1', 'qc': 'passed', 'taxonomic_data': HITS, 'nanoplot': {'processed': {}},
    'comments': [{'type': 'general', 'comment': 'checked'}], 'flagged_top_hits': ['Escherichia coli'], 'flagged_contaminants': [],
}
UPLOAD = {
    'sample_id': 's1', 'lims_id': 'LIMS_new', 'qc': 'unprocessed', 'taxonomic_data': HITS, 'nanoplot': None,
    'comments': {'qc': [], 'other': ''}, 'flagged_top_hits': [], 'flagged_contaminants': [], 'metadata': None,
}


def test_reupload_keeps_review_work_and_results_missing_from_the_upload():
    update = reupload_update(UPLOAD, EXISTING, UPLOADER)
    assert set(update['$set']) == {'taxonomic_data', 'updated_date'}
    assert update['$push']['comments']['comment'] == 'Results re-uploaded'

    reset = reupload_update(UPLOAD, EXISTING, UPLOADER, reset_review=True)
    assert set(reset['$set']) == {'taxonomic_data', 'nanoplot', 'qc', 'comments', 'flagged_top_hits', 'flagged_contaminants', 'updated_date'}
    assert [(c['type'], c['comment']) for c in reset['$set']['comments']] == [('qc', 'Results re-uploaded, review reset')]


def test_new_samples_leave_out_fields_the_upload_lacks():
    sample = new_sample(UPLOAD)
    assert 'metadata' not in sample and 'nanoplot' not in sample
    assert sample['lims_id'] == 'LIMS_new'


def test_qc_is_reset_only_when_the_species_or_abundances_change():
    changed = {**UPLOAD, 'taxonomic_data': {'hits': [{'species': 'Escherichia coli', 'abundance': 100.0}]}}
    update = reupload_update(changed, EXISTING, UPLOADER)
    assert update['$set']['qc'] == 'unprocessed'
    assert 'QC reset' in update['$push']['comments']['comment']

    reordered = {**UPLOAD, 'taxonomic_data': {'hits': HITS['hits'][::-1]}}
    for unchanged in (reordered, {**UPLOAD, 'taxonomic_data': None}):
        assert 'qc' not in reupload_update(unchanged, EXISTING, UPLOADER)['$set']


def test_qc_and_flag_changes_are_recorded_with_who_made_them():
    reset = reupload_update(UPLOAD, EXISTING, UPLOADER, reset_review=True)
    assert reset['$push']['qc_history'] | {'timestamp': None} == {
        'status': 'unprocessed', 'reason': 're-upload', 'user': 'uploader', 'full_name': 'Ada Uploader', 'timestamp': None}
    assert [(e['species'], e['flag'], e['action']) for e in reset['$push']['species_flag_history']['$each']] == [
        ('Escherichia coli', 'top_hit', 'removed')]
    assert 'qc_history' not in reupload_update(UPLOAD, EXISTING, UPLOADER)['$push']

    changes = flag_changes(EXISTING, {'flagged_top_hits': [], 'flagged_contaminants': ['Escherichia coli']}, UPLOADER)
    assert [(e['species'], e['flag'], e['action']) for e in changes] == [
        ('Escherichia coli', 'top_hit', 'removed'), ('Escherichia coli', 'contaminant', 'added')]


def test_qc_reset_compares_unrounded_abundances():
    def hits(first):
        return {'hits': [
            {'species': 'Escherichia coli', 'abundance': 70.0, 'relative_abundance': first},
            {'species': 'Salinibacter ruber', 'abundance': 30.0, 'relative_abundance': 0.3},
        ]}
    existing = {**EXISTING, 'taxonomic_data': hits(0.70001)}
    update = reupload_update({**UPLOAD, 'taxonomic_data': hits(0.70004)}, existing, UPLOADER)
    assert update['$set']['qc'] == 'unprocessed'


def test_reupload_keeps_file_links_and_stats_the_upload_lacks():
    existing = {
        **EXISTING,
        'files': {'krona': 'krona/s1.html', 'fastqc': 'fastqc/s1.html'},
        'nanoplot': {'processed': {'files': {'scatter': 'p.html'}, 'nanostats': {'mean_read_quality': 12.0}}},
    }
    upload = {
        **UPLOAD,
        'files': {'krona': 'krona/s1_v2.html'},
        'nanoplot': {'processed': {'files': {}, 'nanostats': None}, 'unprocessed': {'files': {'scatter': 'u.html'}, 'nanostats': None}},
    }
    update = reupload_update(upload, existing, UPLOADER)
    assert update['$set']['files.krona'] == 'krona/s1_v2.html'
    assert update['$set']['nanoplot.unprocessed'] == {'files': {'scatter': 'u.html'}}
    assert not {'files', 'files.fastqc', 'nanoplot', 'nanoplot.processed'} & update['$set'].keys()

    assert 'files' not in reupload_update({**UPLOAD, 'files': {}}, existing, UPLOADER)['$set']
    assert reupload_update({**UPLOAD, 'files': {}}, existing, UPLOADER, reset_review=True)['$set']['files'] == {}


def test_patch_cannot_change_review_work_or_results():
    for field in ('qc', 'comments', 'flagged_top_hits', 'flagged_contaminants', 'taxonomic_data', 'files', 'nanoplot'):
        with pytest.raises(ValidationError):
            SampleUpdate(**{field: None})
    assert SampleUpdate(lims_id='L1', metadata={'category': 'test'}).model_dump(exclude_unset=True) == {
        'lims_id': 'L1', 'metadata': {'category': 'test'}}


def test_old_comments_are_converted_to_one_list():
    old = {'qc': [{'user': 'qc', 'timestamp': 't1', 'comment': 'low reads'}], 'other': ' sent to lab '}
    assert normalised_comments(old, datetime(2026, 1, 2)) == [
        {'user': 'qc', 'timestamp': 't1', 'comment': 'low reads', 'type': 'qc'},
        {'type': 'general', 'comment': 'sent to lab', 'user': None, 'full_name': None, 'timestamp': '2026-01-02T00:00:00'},
    ]
    assert normalised_comments({'qc': None, 'other': ''}) == normalised_comments(None) == []
    assert normalised_comments([{'comment': 'x'}]) == [{'type': 'qc', 'comment': 'x'}]

    update = reupload_update(UPLOAD, {**EXISTING, 'comments': old}, UPLOADER)
    assert [(c['type'], c['comment']) for c in update['$set']['comments']] == [
        ('qc', 'low reads'), ('general', 'sent to lab'), ('qc', 'Results re-uploaded')]
