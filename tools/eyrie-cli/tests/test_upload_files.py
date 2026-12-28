from eyrie_cli.models import SampleConfig
from eyrie_cli.parser import SampleParser

ABUNDANCE = 'tax_id\tabundance\tspecies\n562\t1.0\tEscherichia coli\n'
SAMPLE = {'sample_id': 'S1', 'sample_name': 'S1', 'lims_id': 'L1', 'sequencing_run_id': 'RUN', 'classification_type': '16S'}


def parse(tmp_path, **files):
    for path in ('results/S[1]_rel-abundance.tsv', 'krona/S1.html', 'nanoplot_processed/a_NanoPlot-report.html',
                 'nanoplot_processed/a_WeightedLogTransformed_HistogramReadlength.html'):
        (tmp_path / path).parent.mkdir(exist_ok=True)
        (tmp_path / path).write_text(ABUNDANCE)
    config = SampleConfig(sample=SAMPLE, analysis_output_dirpath=str(tmp_path),
                          results={'rel_abundance_file': 'S[1]_rel-abundance.tsv'}, **files)
    return SampleParser(config).parse_sample().sample_data


def test_files_not_in_the_config_are_left_out_without_a_warning(tmp_path, capsys):
    sample_data = parse(tmp_path, multiqc={'report_file': None, 'data_file': None})

    assert [taxa.species for taxa in sample_data.taxonomic_abundances] == ['Escherichia coli']
    assert (sample_data.krona_file, sample_data.nanoplot, sample_data.classification_qc) == (None, None, None)
    assert 'Warning' not in capsys.readouterr().out


def test_files_that_do_not_exist_give_a_warning(tmp_path, capsys):
    sample_data = parse(tmp_path, krona={'file': 'S1.html'}, fastqc={'file': 'typo.html'},
                        multiqc={'report_file': None, 'data_file': 'typo.json'},
                        nanoplot={'processed': {'directory': 'nanoplot_processed', 'stats_file': 'typo.txt'}})

    assert (sample_data.krona_file, sample_data.fastqc_file) == ('krona/S1.html', None)
    warnings = capsys.readouterr().out
    for path in ('fastqc/typo.html', 'multiqc/typo.json', 'nanoplot_processed/typo.txt'):
        assert f'{path} not found' in warnings


def test_every_nanoplot_file_can_be_listed(tmp_path, capsys):
    sample_data = parse(tmp_path, nanoplot={'processed': {'directory': 'nanoplot_processed', 'html_files': [
        'a_NanoPlot-report.html', 'a_WeightedLogTransformed_HistogramReadlength.html']}})

    shown = {name: path for name, path in sample_data.nanoplot.processed.dict().items() if path}
    assert shown == {'report': 'nanoplot_processed/a_NanoPlot-report.html'}
    assert 'Warning' not in capsys.readouterr().out
