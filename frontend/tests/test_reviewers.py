from eyrie_app.blueprints.samples.views import export_rows
from eyrie_app.utils.template_filters import flag_reviewers_filter, qc_reviewer_filter


def flag_entry(species, flag, action, user):
    return {'species': species, 'flag': flag, 'action': action, 'user': user, 'full_name': None, 'timestamp': f'{user}-time'}


SAMPLE = {
    'lims_id': 'L1',
    'qc': 'passed',
    'qc_history': [{'status': 'passed', 'user': 'qc', 'full_name': 'Q C', 'timestamp': '2026-12-07T10:00:00'}],
    'taxonomic_data': {'hits': [{'species': 'A'}, {'species': 'B'}]},
    'flagged_top_hits': ['A', 'B', 'Gone'],
    'flagged_contaminants': ['A'],
    'comments': [
        {'type': 'general', 'comment': 'sent to lab', 'timestamp': '2026-12-07T09:00:00'},
        {'type': 'qc', 'comment': 'low reads', 'timestamp': '2026-12-07T10:00:00'},
    ],
    'species_flag_history': [
        flag_entry('A', 'top_hit', 'added', 'first'),
        flag_entry('A', 'top_hit', 'removed', 'remover'),
        flag_entry('A', 'top_hit', 'added', 'second'),
        flag_entry('A', 'contaminant', 'added', 'contaminant'),
        flag_entry('B', 'top_hit', 'removed', 'remover'),
    ],
}


def test_flag_reviewers_replay_removals_per_species_and_flag():
    reviewers = {key: entry['user'] for key, entry in flag_reviewers_filter(SAMPLE).items()}
    assert reviewers == {('A', 'top_hit'): 'second', ('A', 'contaminant'): 'contaminant'}

    removed = {**SAMPLE, 'flagged_top_hits': [], 'flagged_contaminants': []}
    assert flag_reviewers_filter(removed) == {}


def test_qc_reviewer_ignores_resets_on_re_upload():
    reset = {**SAMPLE, 'qc': 'unprocessed', 'qc_history': [
        *SAMPLE['qc_history'], {'status': 'unprocessed', 'reason': 're-upload', 'user': 'uploader'}]}
    assert qc_reviewer_filter(SAMPLE)['user'] == 'qc'
    assert qc_reviewer_filter(reset) is None


def test_export_lists_each_current_flag_with_its_reviewer():
    assert list(export_rows(SAMPLE, 'lims_id')) == [
        ['L1', 'qc_status', 'passed', 'low reads', 'Q C', '2026-12-07T10:00:00'],
        ['L1', 'top_hits', 'A', '', 'second', 'second-time'],
        ['L1', 'top_hits', 'B', '', 'unknown', ''],
        ['L1', 'contaminants', 'A', '', 'contaminant', 'contaminant-time'],
    ]
    unreviewed = {'lims_id': 'L2', 'qc': 'unprocessed'}
    assert list(export_rows(unreviewed, 'lims_id')) == [
        ['L2', 'qc_status', 'unprocessed', '', '', ''],
        ['L2', 'top_hits', '', '', '', ''],
        ['L2', 'contaminants', '', '', '', ''],
    ]
