from eyrie_api.database.async_sample_operations import flag_changes, reupload_update

UPLOADER = {'username': 'uploader', 'full_name': 'Ada Uploader'}
HITS = {'hits': [{'species': 'Escherichia coli', 'abundance': 70.0}, {'species': 'Salinibacter ruber', 'abundance': 30.0}]}
EXISTING = {
    'sample_id': 's1', 'lims_id': 'LIMS_s1', 'qc': 'passed', 'taxonomic_data': HITS, 'nanoplot': {'processed': {}},
    'comments': {'qc': [], 'other': 'checked'}, 'flagged_top_hits': ['Escherichia coli'], 'flagged_contaminants': [],
}
UPLOAD = {
    'sample_id': 's1', 'lims_id': 'LIMS_new', 'qc': 'unprocessed', 'taxonomic_data': HITS, 'nanoplot': None,
    'comments': {'qc': [], 'other': ''}, 'flagged_top_hits': [], 'flagged_contaminants': [], 'metadata': None,
}


def test_reupload_keeps_review_work_and_results_missing_from_the_upload():
    update = reupload_update(UPLOAD, EXISTING, UPLOADER)
    assert set(update['$set']) == {'taxonomic_data', 'updated_date'}
    assert update['$push']['comments.qc']['comment'] == 'Results re-uploaded'

    reset = reupload_update(UPLOAD, EXISTING, UPLOADER, reset_review=True)
    assert set(reset['$set']) == {'taxonomic_data', 'nanoplot', 'qc', 'comments', 'flagged_top_hits', 'flagged_contaminants', 'updated_date'}
    assert reset['$set']['comments']['qc'][-1]['comment'] == 'Results re-uploaded, review reset'


def test_qc_is_reset_only_when_the_species_or_abundances_change():
    changed = {**UPLOAD, 'taxonomic_data': {'hits': [{'species': 'Escherichia coli', 'abundance': 100.0}]}}
    update = reupload_update(changed, EXISTING, UPLOADER)
    assert update['$set']['qc'] == 'unprocessed'
    assert 'QC reset' in update['$push']['comments.qc']['comment']

    reordered = {**UPLOAD, 'taxonomic_data': {'hits': HITS['hits'][::-1]}}
    for unchanged in (reordered, {**UPLOAD, 'taxonomic_data': None}):
        assert 'qc' not in reupload_update(unchanged, EXISTING, UPLOADER)['$set']


def test_qc_and_flag_changes_are_recorded_with_who_made_them():
    reset = reupload_update(UPLOAD, EXISTING, UPLOADER, reset_review=True)
    assert reset['$push']['qc_history'] | {'timestamp': None} == {
        'status': 'unprocessed', 'user': 'uploader', 'full_name': 'Ada Uploader', 'timestamp': None}
    assert [(e['species'], e['flag'], e['action']) for e in reset['$push']['species_flag_history']['$each']] == [
        ('Escherichia coli', 'top_hit', 'removed')]
    assert 'qc_history' not in reupload_update(UPLOAD, EXISTING, UPLOADER)['$push']

    changes = flag_changes(EXISTING, {'flagged_top_hits': [], 'flagged_contaminants': ['Escherichia coli']}, UPLOADER)
    assert [(e['species'], e['flag'], e['action']) for e in changes] == [
        ('Escherichia coli', 'top_hit', 'removed'), ('Escherichia coli', 'contaminant', 'added')]
