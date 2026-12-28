# eyrie-cli

Command line tool for uploading sequencing analysis results to Eyrie.

It replaces eyrie-popup, whose last version is 0.5.0. `popup upload` and `popup test-connection` are now `eyrie-cli upload` and `eyrie-cli test-connection`, with the same options, and existing sample YAML files still work. There is no `generate-config`: the pipeline writes the YAML, as described in [Sample YAML](#sample-yaml).

## Features

- **Pipeline Software Abstraction**: Support for multiple analysis pipelines (TRANA, MetaVal, etc.)
- **YAML Configuration**: Flexible configuration format for describing analysis runs
- **Multi-format Support**: Parse FastQC, Krona, MultiQC, NanoPlot, and taxonomic abundance files
- **Sample Metadata Batch Upload**: Upload sample metadata from TSV/CSV files
- **Sequencing Run Metadata**: Upload sequencing run metadata from markdown report files
- **Pipeline Data Upload**: Upload structured pipeline execution data and reports
- **Contamination Detection**: Automatic flagging of potential contaminants
- **API Integration**: Direct upload to Eyrie database via REST API
- **CLI Interface**: Easy-to-use command line tool with dry-run support

## Installation

```bash
cd tools/eyrie-cli
pip install -e .
```

### Python Version Compatibility

eyrie-cli supports Python 3.11 through 3.13. It is **not compatible with Python 3.14+** due to dependencies on Pydantic v1. Emu results are parsed with [emuse](https://github.com/kclinmicro/emuse).

## Quick Start

### Test Connection

First, verify you can connect to your Eyrie API:

```bash
eyrie-cli test-connection --api http://localhost:3000/api --username admin --password admin
```

### Upload a Single Sample

Upload a sample from the YAML the pipeline wrote for it:

```bash
eyrie-cli upload --sample barcode01.yaml --api http://localhost:3000/api --username admin --password admin
```

## Sample Data Operations

### 1. Upload Sample Data

**Purpose**: Processes analysis files (FastQC, Krona, NanoPlot, taxonomic data) and uploads structured data to Eyrie.

**When to use**: After the pipeline has run, with the [YAML](#sample-yaml) it wrote for each sample.

```bash
# Upload sample analysis data
eyrie-cli upload --sample config.yaml --api http://localhost:3000/api --username admin --password admin

# Upload with dry-run to test without actually uploading
eyrie-cli upload --sample config.yaml --dry-run --verbose

# Re-upload, resetting the QC status, comments and top hit/contaminant flags and removing results not in this upload
eyrie-cli upload --sample config.yaml --force
```

Uploading a sample that already exists replaces the pipeline results in the upload and keeps its comments, top hit and contaminant flags, metadata and LIMS ID. Results missing from the upload, such as NanoPlot statistics, are kept. The QC status is kept unless the species or abundances changed, in which case it goes back to unprocessed. The re-upload is noted in the sample's QC comments.

A missing, ambiguous or unreadable rel-abundance file fails the sample. Any other file that is missing or unreadable is left out, with a warning.

### 2. Upload Sample Metadata

**Purpose**: Uploads sample metadata from TSV/CSV files containing sample information like sample type, material, extraction kit, etc.

**When to use**: When you have batch metadata files with sample information that needs to be added to existing or new samples.

```bash
# Upload sample metadata only, creating missing samples
eyrie-cli upload --sample-metadata sample_metadata.tsv --create-missing --api http://localhost:3000/api --username admin --password admin

# Upload sample metadata for existing samples only
eyrie-cli upload --sample-metadata sample_metadata.tsv --api http://localhost:3000/api --username admin --password admin
```

**Sample metadata file format** (TSV/CSV):
```tsv
sample_id	lims_id	category	sample_type	material	extraction_kit	library_prep_kit	dilution	spike_concentration
barcode01	LIMS-0001	validation	clinical	saliva	Kit_A	PrepKit_B	1:10	IC3
barcode02	LIMS-0002	production	clinical	stool	Kit_A	PrepKit_B	1:1	IC4
barcode03	LIMS-0003	production	negative control	water	Kit_A	PrepKit_B	1:1	IC4
```

`lims_id` sets the sample's LIMS ID. `category` is one of `production`, `validation` or `test`, and `sample_type` one of `clinical`, `negative control` or `positive control`. Uploading a metadata file replaces the stored metadata of each sample in it.

The `--create-missing` flag allows the tool to create new sample entries for samples that don't exist in the database.

### 3. Combined Sample Operations

**Purpose**: Upload both sample analysis data and metadata together in a single command.

**When to use**: When you have both analysis results and metadata to upload simultaneously.

```bash
# Upload both sample data and sample metadata together
eyrie-cli upload --sample config.yaml --sample-metadata sample_metadata.tsv --api http://localhost:3000/api --username admin --password admin
```

## Sequencing Run Operations

### 1. Upload Sequencing Run Metadata

**Purpose**: Uploads sequencing run metadata (device info, start time, flow cell ID, etc.) from markdown report files containing JSON metadata blocks.

**When to use**: When you have sequencing run report files that contain JSON metadata about the sequencing instrument and run parameters.

```bash
# Upload sequencing run metadata from markdown file
eyrie-cli upload --sequencing-run-metadata report.md --sequencing-run-id RUN123 --api http://localhost:3000/api --username admin --password admin
```

**Markdown file format**: The tool extracts JSON blocks from markdown files:
````markdown
# Sequencing Run Report

## Metadata
```json
{
  "exp_start_time": "2025-09-30T09:46:56Z",
  "device_id": "MN12345",
  "flow_cell_id": "FC123456",
  "hostname": "sequencer-01"
}
```
````

### 2. Upload Pipeline Files

**Purpose**: Uploads structured pipeline execution data (parameters, execution trace, software versions) and HTML reports for sequencing run-level analysis.

**When to use**: When you want to upload pipeline execution information and reports associated with a sequencing run.

```bash
# Upload pipeline files with specific datetime suffix
eyrie-cli upload --analysis-output-dirpath /path/to/analysis-files/results/trana --pipeline-datetime-suffix 2025-09-30_09-46-56 --sequencing-run-id RUN123 --api http://localhost:3000/api --username admin --password admin

# Specify different pipeline software
eyrie-cli upload --analysis-output-dirpath /path/to/analysis-files/results/trana --pipeline-software metaval --pipeline-datetime-suffix 2025-09-30_09-46-56 --sequencing-run-id RUN123 --api http://localhost:3000/api --username admin --password admin
```

**Required arguments for pipeline upload:**
- `--analysis-output-dirpath`: Path to analysis results directory
- `--pipeline-datetime-suffix`: Datetime suffix to identify specific pipeline files (format: YYYY-MM-DD_HH-MM-SS)
- `--sequencing-run-id`: Sequencing run identifier

**Optional arguments:**
- `--pipeline-software`: Pipeline software used (default: 'trana')

**Alternative**: Set `EYRIE_ANALYSIS_OUTPUT_DIRPATH` environment variable instead of using `--analysis-output-dirpath` argument.

## Utility Commands

### Test Connection

**Purpose**: Verifies connectivity to the Eyrie API and tests authentication.

```bash
eyrie-cli test-connection --api http://localhost:3000/api --username admin --password admin
```

### Dry Run Mode

**Purpose**: Parse and validate data without actually uploading to the database.

**When to use**: To test configuration and data parsing before actual upload.

```bash
# Test sample upload without uploading
eyrie-cli upload --sample config.yaml --dry-run --verbose

# Test metadata upload without uploading
eyrie-cli upload --sample-metadata sample_metadata.tsv --dry-run --verbose
```

## Configuration Reference

### Sample YAML

The pipeline writes one YAML for each sample, saying where its results are. TRANA writes them to `yaml/`.

- `analysis_output_dirpath` and everything in `sample` except `barcode` and `pipeline_software` are required. The other sections are optional: leave out the ones the pipeline has no files for.
- `analysis_output_dirpath` has to be in the directory Eyrie serves analysis files from. Each `directory` is relative to it, and each file to its `directory`.
- `rel_abundance_file` is required in `results`. It can be a pattern, such as `barcode01*.fastq_rel-abundance.tsv`, that matches one file.
- `html_files` can list every NanoPlot plot. Eyrie shows the report, the two length and quality plots, the two read length histograms and the yield by length.

```yaml
# Sample information
sample:
  sample_id: "barcode01"
  sample_name: "Sample_BC01"
  lims_id: "LIMS_BC01_001"
  barcode: "barcode01"
  sequencing_run_id: "RUN_2025_09_30"
  classification_type: "16S"  # or "ITS"
  pipeline_software: "trana"  # or "metaval", etc.

# Analysis output directory containing pipeline output directories
analysis_output_dirpath: "/path/to/analysis-files/results/trana"

# Quality control files
fastqc:
  enabled: true
  directory: "fastqc"
  file: "barcode01_fastqc.html"

# Taxonomic classification plots
krona:
  enabled: true
  directory: "krona"
  file: "barcode01_krona.html"

# Nanopore-specific plots and statistics
nanoplot:
  unprocessed:
    enabled: true
    directory: "nanoplot_unprocessed"
    stats_file: "barcode01_nanoplot_unprocessed_NanoStats.txt"
    html_files:
      - "barcode01_nanoplot_unprocessed_NanoPlot-report.html"
      - "barcode01_nanoplot_unprocessed_LengthvsQualityScatterPlot_dot.html"
      # ... additional HTML files
  processed:
    enabled: true
    directory: "nanoplot_processed" 
    stats_file: "barcode01_nanoplot_processed_NanoStats.txt"
    html_files:
      - "barcode01_nanoplot_processed_NanoPlot-report.html"
      - "barcode01_nanoplot_processed_LengthvsQualityScatterPlot_dot.html"
      # ... additional HTML files

# Analysis results
results:
  enabled: true
  directory: "results"
  rel_abundance_file: "barcode01_filtered.fastq_rel-abundance.tsv"
  read_assignment_file: "barcode01_filtered.fastq_read-assignment-distributions.tsv"  # optional

# MultiQC aggregated reports (optional)
multiqc:
  enabled: true
  directory: "multiqc"
  report_file: "multiqc_report.html"
  data_file: "multiqc_data/multiqc_data.json"
```

### Analysis Directory Structure

The tool expects analysis files to be organized as follows:

```
{analysis_output_dirpath}/     # e.g., /path/to/analysis-files/results/trana 
├── pipeline_info/             # Pipeline execution data
│   ├── params_*.json          # Pipeline parameters
│   ├── execution_trace_*.txt  # Task execution trace
│   ├── software_versions.yml  # Software version information
│   ├── execution_report_*.html    # Execution report
│   ├── execution_timeline_*.html  # Timeline visualization
│   └── pipeline_dag_*.html        # Pipeline DAG visualization
├── fastqc/                    # Quality control reports
│   └── {sample_id}_fastqc.html
├── krona/                     # Taxonomic plots
│   └── {sample_id}_krona.html
├── nanoplot_processed/        # Quality plots (processed)
│   ├── {sample_id}_nanoplot_processed_NanoStats.txt
│   └── {sample_id}_nanoplot_processed_*.html
├── nanoplot_unprocessed/      # Quality plots (unprocessed)
│   ├── {sample_id}_nanoplot_unprocessed_NanoStats.txt
│   └── {sample_id}_nanoplot_unprocessed_*.html
├── results/                   # Analysis results
│   └── {sample_id}_filtered.fastq_rel-abundance.tsv
└── multiqc/                   # Aggregated reports (optional)
    └── multiqc_report.html
```

### Environment Variables

eyrie-cli supports configuration through environment variables:

- `EYRIE_ANALYSIS_OUTPUT_DIRPATH`: Analysis results directory path
  - Used for pipeline file discovery during upload
  - Example: `/path/to/analysis-files/results/trana`
  - Can replace `--analysis-output-dirpath` argument

- `EYRIE_USER`: Default username for API authentication
- `EYRIE_PASSWORD`: Default password for API authentication

## File Types & Data Processing

### Supported File Types

- **FastQC**: HTML quality control reports per sample
- **Krona**: Interactive taxonomic classification plots (HTML)
- **MultiQC**: Aggregated quality control reports (HTML)
- **NanoPlot**: Nanopore-specific quality plots and statistics (HTML + TXT)
- **Taxonomic Abundances**: Relative abundance TSV files
- **Pipeline Files**: Execution data (JSON, TXT, YAML) and reports (HTML)

### Data Processing Pipeline

1. **File Discovery**: Locates analysis files based on configuration
2. **Data Parsing**: Extracts structured data from various file formats
3. **Validation**: Validates parsed data against expected schemas
4. **Contamination Detection**: Applies contamination rules to taxonomic data
5. **Format Conversion**: Converts data to Eyrie database format
6. **API Upload**: Uploads structured data via REST API

## Advanced Features

### Contamination Detection

The tool automatically detects potential contaminants based on:

- Species names matching suspected contaminants list
- Abundance thresholds (configurable)
- Custom contamination rules
- Known environmental contaminants

Detected contaminants are flagged in the uploaded data for review.

### API Integration

Sample data uploaded to Eyrie includes:

- **Quality Control Status**: Automatically determined based on contamination
- **Statistical Summaries**: Aggregated metrics from NanoStats
- **File References**: Paths to HTML reports for visualization
- **Taxonomic Classification Data**: Structured taxonomic abundance information
- **Contamination Flags**: Automatically flagged potential contaminants
- **QC Comments**: Structured comments for quality control workflow

### Pipeline Data Integration

Sequencing run data includes:

- **Execution Parameters**: Complete pipeline configuration
- **Performance Metrics**: Task execution times and resource usage  
- **Software Versions**: Complete software environment snapshot
- **HTML Reports**: Interactive execution reports and visualizations
- **Workflow Provenance**: Complete audit trail of analysis steps

## Development

### Installation for Development

```bash
cd tools/eyrie-cli
pip install -e ".[dev]"
```

### Running Tests

```bash
# Run all tests
python -m pytest

# Run with coverage
python -m pytest --cov=eyrie_cli

# Run specific test file
python -m pytest tests/test_parser.py
```

### Code Style

```bash
# Format code
black eyrie_cli/

# Type checking
mypy eyrie_cli/

# Linting
flake8 eyrie_cli/
```

### Releasing

eyrie-cli is versioned independently of Eyrie and is not published by GitHub releases. Publishing to PyPI and Docker Hub is triggered by pushing a tag that matches `eyrie_cli/__version__.py`:

```bash
git tag eyrie-cli-v1.0.0
git push origin eyrie-cli-v1.0.0
```

## Troubleshooting

### Common Issues

**Connection Errors:**
```bash
# Test API connectivity
eyrie-cli test-connection --api http://localhost:3000/api --username admin --password admin
```

**File Not Found Errors:**
- Verify `analysis_output_dirpath` points to correct directory
- Check file naming conventions match sample IDs
- Use `--dry-run --verbose` to debug file discovery

**Authentication Errors:**
- Verify username/password credentials
- Check user has appropriate permissions (uploader or admin role)
- Verify API URL is correct

**Configuration Errors:**
- Use `eyrie-cli upload --help` to see all options
- Validate YAML syntax in configuration files
- Check required vs optional fields in configuration

### Debug Mode

Use verbose output and dry-run mode for troubleshooting:

```bash
eyrie-cli upload --sample config.yaml --dry-run --verbose --api http://localhost:3000/api
```