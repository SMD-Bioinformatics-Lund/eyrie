from eyrie_api.database.async_sample_operations import reupload_update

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
    update = reupload_update(UPLOAD, EXISTING, 'uploader')
    assert set(update['$set']) == {'taxonomic_data', 'updated_date'}
    assert update['$push']['comments.qc']['comment'] == 'Results re-uploaded'

    reset = reupload_update(UPLOAD, EXISTING, 'uploader', reset_review=True)
    assert set(reset['$set']) == {'taxonomic_data', 'nanoplot', 'qc', 'comments', 'flagged_top_hits', 'flagged_contaminants', 'updated_date'}
    assert reset['$set']['comments']['qc'][-1]['comment'] == 'Results re-uploaded, review reset'


def test_qc_is_reset_only_when_the_species_or_abundances_change():
    changed = {**UPLOAD, 'taxonomic_data': {'hits': [{'species': 'Escherichia coli', 'abundance': 100.0}]}}
    update = reupload_update(changed, EXISTING, 'uploader')
    assert update['$set']['qc'] == 'unprocessed'
    assert 'QC reset' in update['$push']['comments.qc']['comment']

    reordered = {**UPLOAD, 'taxonomic_data': {'hits': HITS['hits'][::-1]}}
    for unchanged in (reordered, {**UPLOAD, 'taxonomic_data': None}):
        assert 'qc' not in reupload_update(unchanged, EXISTING, 'uploader')['$set']


def test_qc_reset_compares_unrounded_abundances():
    def hits(first):
        return {'hits': [
            {'species': 'Escherichia coli', 'abundance': 70.0, 'relative_abundance': first},
            {'species': 'Salinibacter ruber', 'abundance': 30.0, 'relative_abundance': 0.3},
        ]}
    existing = {**EXISTING, 'taxonomic_data': hits(0.70001)}
    update = reupload_update({**UPLOAD, 'taxonomic_data': hits(0.70004)}, existing, 'uploader')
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
    update = reupload_update(upload, existing, 'uploader')
    assert update['$set']['files.krona'] == 'krona/s1_v2.html'
    assert update['$set']['nanoplot.unprocessed'] == {'files': {'scatter': 'u.html'}}
    assert not {'files', 'files.fastqc', 'nanoplot', 'nanoplot.processed'} & update['$set'].keys()

    assert 'files' not in reupload_update({**UPLOAD, 'files': {}}, existing, 'uploader')['$set']
    assert reupload_update({**UPLOAD, 'files': {}}, existing, 'uploader', reset_review=True)['$set']['files'] == {}
