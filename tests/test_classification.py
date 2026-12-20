import pytest
from pydantic import ValidationError

from eyrie.api.models.settings import ClassificationThresholds, SpikeSettings
from eyrie.api.routes.seqruns import calculate_seqrun_stats
from eyrie.api.utils.classification import classify_sample, comparison_signature, detected_spike, obsolete_flags

SPIKE = 'Salinibacter ruber'
SETTINGS = {'species': [SPIKE], 'normaliser': SPIKE}


def sample(sample_id, hits):
    return {'sample_id': sample_id, 'sample_name': sample_id.upper(), 'taxonomic_data': {'hits': [
        {'species': species, 'relative_abundance': abundance} for species, abundance in hits
    ]}}


def flags(result, species):
    return next(hit for hit in result['hits'] if hit['species'] == species)


def test_only_analysed_controls_other_than_the_sample_are_compared():
    clinical = sample('s1', [('Escherichia coli', 0.7)])
    without_results = [
        {'sample_id': f'nc{i}', 'sample_name': f'NC{i}', 'taxonomic_data': data}
        for i, data in ((1, None), (3, {}), (4, {'hits': None}))
    ]
    without_species = sample('nc2', [])

    result = classify_sample(clinical, [clinical, *without_results, without_species], SETTINGS)

    assert result['negative_controls'] == ['NC2']
    assert result['excluded_controls'] == ['NC1', 'NC3', 'NC4']
    assert flags(result, 'Escherichia coli')['absent_in_controls']


@pytest.mark.parametrize('spike_abundance, enriched', [(0.1, True), (0, False), (float('nan'), False)])
def test_enrichment_needs_a_positive_spike_in_the_sample(spike_abundance, enriched):
    historical_control = {'sample_id': 'nc1', 'taxonomic_data': {'hits': [
        {'species': 'Escherichia coli', 'abundance': 0.1}, {'species': SPIKE, 'abundance': 10.0},
    ]}}
    result = classify_sample(
        sample('s1', [('Escherichia coli', 0.5), (SPIKE, spike_abundance)]), [historical_control], SETTINGS
    )
    assert flags(result, 'Escherichia coli')['enriched'] is enriched
    assert flags(result, 'Escherichia coli')['enrichment_unchecked_against'] == ([] if enriched else ['nc1'])


def test_a_control_without_the_spike_is_reported_as_unchecked():
    with_spike = sample('nc1', [('Escherichia coli', 0.001), (SPIKE, 0.1)])
    without_spike = sample('nc2', [('Escherichia coli', 0.001)])
    result = classify_sample(sample('s1', [('Escherichia coli', 0.5), (SPIKE, 0.1)]), [with_spike, without_spike], SETTINGS)

    assert not flags(result, 'Escherichia coli')['enriched']
    assert flags(result, 'Escherichia coli')['enrichment_unchecked_against'] == ['NC2']
    assert result['controls_without_normaliser'] == ['NC2']


def test_detected_spike_is_the_most_abundant_ignoring_case_and_order():
    hits = sample('s1', [('Agrobacterium fabrum', 0.01), ('salinibacter ruber', 0.2)])
    assert detected_spike(hits, ['Agrobacterium fabrum', SPIKE]) == 'salinibacter ruber'


def test_spike_settings_are_validated_ignoring_case():
    assert SpikeSettings(species=[f' {SPIKE} '], normaliser=SPIKE.lower()).normaliser == SPIKE
    for species, normaliser in (([SPIKE, SPIKE.upper()], None), ([SPIKE, ' '], None), ([SPIKE], 'Imtechella halotolerans')):
        with pytest.raises(ValidationError):
            SpikeSettings(species=species, normaliser=normaliser)


@pytest.mark.parametrize('fold, cutoff', [(0, 0.005), (float('nan'), 0.005), (25, 1.5), (25, -0.1)])
def test_unusable_thresholds_are_rejected(fold, cutoff):
    with pytest.raises(ValidationError):
        ClassificationThresholds(enrichment_fold=fold, low_abundance_cutoff=cutoff)


def test_classification_uses_the_thresholds_frozen_for_the_run():
    run_settings = {**SETTINGS, 'enrichment_fold': 1000, 'low_abundance_cutoff': 0.6}
    result = classify_sample(
        sample('s1', [('Escherichia coli', 0.5), (SPIKE, 0.1)]),
        [sample('nc1', [('Escherichia coli', 0.001), (SPIKE, 0.1)])],
        run_settings,
    )
    assert result['thresholds'] == {'enrichment_fold': 1000, 'low_abundance_cutoff': 0.6}
    assert not flags(result, 'Escherichia coli')['enriched']
    assert flags(result, 'Escherichia coli')['low_abundance']


def test_run_statistics_count_flags_on_current_species_apart_from_obsolete_ones():
    current = {**sample('s1', [('Escherichia coli', 0.9)]), 'flagged_top_hits': ['Escherichia coli']}
    dropped = {**sample('s2', [('Escherichia coli', 0.9)]),
               'flagged_top_hits': ['Klebsiella oxytoca'], 'flagged_contaminants': ['Ralstonia pickettii']}

    stats = calculate_seqrun_stats([current, dropped], [SPIKE])

    assert obsolete_flags(dropped) == ['Klebsiella oxytoca', 'Ralstonia pickettii']
    assert stats['true_hits'] == 1
    assert stats['obsolete_flag_samples'] == 1


def test_comparison_signature_changes_only_with_what_the_reviewer_sees():
    tested = sample('s1', [('Escherichia coli', 0.6), (SPIKE, 0.4)])
    clean = sample('nc1', [(SPIKE, 0.9), ('Cutibacterium acnes', 0.1)])
    contaminated = sample('nc1', [(SPIKE, 0.9), ('Escherichia coli', 0.1)])
    renamed = {**clean, 'sample_name': 'renamed'}
    reordered = {**tested, 'taxonomic_data': {'hits': tested['taxonomic_data']['hits'][::-1]}}

    signature = comparison_signature(classify_sample(tested, [clean], SETTINGS))
    assert comparison_signature(classify_sample(reordered, [renamed], SETTINGS)) == signature
    assert comparison_signature(classify_sample(tested, [contaminated], SETTINGS)) != signature
    assert comparison_signature(classify_sample(tested, [clean], {**SETTINGS, 'low_abundance_cutoff': 0.5})) != signature
