from pathlib import Path

import pytest
import yaml
from click.testing import CliRunner

from popup.cli import cli
from popup.models import SampleConfig
from popup.parser import SampleParser

ABUNDANCE = 'results/barcode01.fastq_rel-abundance.tsv'
ALL_FILES = {
    '--emu-rel-abundance': [ABUNDANCE],
    '--emu-read-assignment': ['results/barcode01.fastq_read-assignment-distributions.tsv'],
    '--fastqc': ['fastqc/barcode01_fastqc.html'],
    '--krona': ['krona/barcode01_krona.html'],
    '--multiqc': ['multiqc/multiqc_report.html'],
    '--multiqc-data': ['multiqc/multiqc_data/multiqc_data.json'],
    '--nanoplot-unprocessed': ['nanoplot_unprocessed/a_NanoPlot-report.html', 'nanoplot_unprocessed/a_Yield_By_Length.html'],
    '--nanostats-unprocessed': ['nanoplot_unprocessed/a_NanoStats.txt'],
    '--nanoplot-processed': ['nanoplot_processed/a_NanoPlot-report.html'],
    '--nanostats-processed': ['nanoplot_processed/a_NanoStats.txt'],
}


def generate_config(tmp_path, analysis, files):
    output = tmp_path / 'config.yaml'
    options = [text for option, paths in files.items() for path in paths for text in (option, str(path))]
    result = CliRunner().invoke(cli, ['generate-config', '--analysis-output-dirpath', str(analysis),
                                      '--sample-id', 'barcode01', '--output', str(output), *options])
    return result, yaml.safe_load(output.read_text()) if output.exists() else None


def config_files(config):
    """Every file in the config, as directory/file."""
    tools = [config.get(tool) for tool in ('results', 'fastqc', 'krona', 'multiqc')] + list(config.get('nanoplot', {}).values())
    files = []
    for tool in filter(None, tools):
        for key, value in tool.items():
            if key not in ('enabled', 'directory') and value:
                files += [f"{tool['directory']}/{name}" for name in (value if isinstance(value, list) else [value])]
    return sorted(files)


@pytest.fixture(autouse=True)
def current_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


@pytest.mark.parametrize('given_as', ['full paths', 'paths relative to the current directory'])
def test_each_file_goes_into_the_config_without_having_to_exist(tmp_path, given_as):
    analysis = tmp_path / 'not-published-yet'
    start = analysis if given_as == 'full paths' else Path('not-published-yet')
    files = {option: [start / path for path in paths] for option, paths in ALL_FILES.items()}

    result, config = generate_config(tmp_path, analysis, files)

    assert result.exit_code == 0, result.output
    assert config['analysis_output_dirpath'] == str(analysis)
    assert config_files(config) == sorted(path for paths in ALL_FILES.values() for path in paths)


def test_paths_starting_with_a_relative_directory(tmp_path):
    result, config = generate_config(tmp_path, 'results/trana', {'--emu-rel-abundance': [f'results/trana/{ABUNDANCE}']})

    assert result.exit_code == 0, result.output
    assert config_files(config) == [ABUNDANCE]


def test_a_directory_with_the_same_name_inside_it(tmp_path):
    result, config = generate_config(tmp_path, 'results', {'--emu-rel-abundance': [f'results/{ABUNDANCE}'], '--krona': ['results/krona.html']})

    assert result.exit_code == 0, result.output
    assert config_files(config) == ['./krona.html', ABUNDANCE]


@pytest.mark.parametrize('directory, start', [('link', 'trana'), ('trana', 'link')])
def test_directory_or_file_given_through_a_symbolic_link(tmp_path, directory, start):
    (tmp_path / 'trana').mkdir()
    (tmp_path / 'link').symlink_to(tmp_path / 'trana')
    result, config = generate_config(tmp_path, tmp_path / directory, {'--emu-rel-abundance': [tmp_path / start / ABUNDANCE]})

    assert result.exit_code == 0, result.output
    assert config_files(config) == [ABUNDANCE]


def test_published_files_that_are_symbolic_links(tmp_path):
    (tmp_path / 'work').mkdir()
    (tmp_path / 'work' / 'krona.html').write_text('krona')
    (tmp_path / 'trana').mkdir()
    (tmp_path / 'trana' / 'krona.html').symlink_to(tmp_path / 'work' / 'krona.html')
    result, config = generate_config(tmp_path, tmp_path / 'trana', {
        '--emu-rel-abundance': [tmp_path / 'trana' / ABUNDANCE], '--krona': [tmp_path / 'trana' / 'krona.html']})

    assert result.exit_code == 0, result.output
    assert config['krona']['file'] == 'krona.html'


def test_files_that_are_not_given_are_left_out(tmp_path):
    result, config = generate_config(tmp_path, tmp_path, {'--emu-rel-abundance': [ABUNDANCE]})

    assert result.exit_code == 0, result.output
    assert set(config) == {'sample', 'analysis_output_dirpath', 'results'}
    assert config['results']['read_assignment_file'] is None


def test_the_rel_abundance_file_is_required(tmp_path):
    result, config = generate_config(tmp_path, tmp_path, {})

    assert result.exit_code != 0
    assert '--emu-rel-abundance' in result.output
    assert config is None


@pytest.mark.parametrize('path', ['/somewhere/else/abundance.tsv', '../abundance.tsv'])
def test_a_file_eyrie_could_not_serve_is_refused(tmp_path, path):
    result, config = generate_config(tmp_path, tmp_path / 'trana', {'--emu-rel-abundance': [path]})

    assert result.exit_code != 0
    assert 'is not in the analysis output directory' in result.output
    assert config is None


def test_upload_reads_a_file_with_wildcard_characters_in_its_name(tmp_path):
    (tmp_path / 'bc[1]_rel-abundance.tsv').write_text('tax_id\tabundance\tspecies\n562\t1.0\tEscherichia coli\n')
    result, config = generate_config(tmp_path, tmp_path, {'--emu-rel-abundance': ['bc[1]_rel-abundance.tsv']})

    assert len(SampleParser(SampleConfig(**config)).parse_sample().sample_data.taxonomic_abundances) == 1


def test_upload_reads_the_given_files_and_warns_about_missing_ones(tmp_path, capsys):
    for path in (ABUNDANCE, 'nanoplot_processed/a_Dynamic_Histogram.html', 'elsewhere/krona.html', 'nanoplot_processed/a_NanoPlot-report.html'):
        (tmp_path / path).parent.mkdir(exist_ok=True)
        (tmp_path / path).write_text('tax_id\tabundance\tspecies\n562\t1.0\tEscherichia coli\n')
    result, config = generate_config(tmp_path, tmp_path, {
        '--emu-rel-abundance': [ABUNDANCE], '--krona': ['elsewhere/krona.html'], '--fastqc': ['fastqc/typo.html'],
        '--multiqc-data': ['multiqc/typo.json'], '--nanoplot-processed': ['nanoplot_processed/a_NanoPlot-report.html', 'nanoplot_processed/a_Dynamic_Histogram.html'],
    })
    assert result.exit_code == 0, result.output

    sample_data = SampleParser(SampleConfig(**config)).parse_sample().sample_data

    assert [taxa.species for taxa in sample_data.taxonomic_abundances] == ['Escherichia coli']
    assert sample_data.krona_file == 'elsewhere/krona.html'
    assert sample_data.nanoplot.processed.report == 'nanoplot_processed/a_NanoPlot-report.html'
    assert (sample_data.fastqc_file, sample_data.classification_qc) == (None, None)
    warnings = capsys.readouterr().out
    assert 'fastqc/typo.html not found' in warnings and 'multiqc/typo.json not found' in warnings
    assert 'a_Dynamic_Histogram.html is not one of the NanoPlot files Eyrie shows' in warnings
