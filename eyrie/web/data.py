"""
What the pages read and change, through the same functions as the API, with data as the API returns it
"""
import os
from typing import Any, Dict, Iterable, List, Optional

from flask import abort, current_app, jsonify, send_file, send_from_directory
from werkzeug.utils import safe_join

from ..api.http import HTTPException as ApiError, validated
from ..api.models.auth import UserCreate, UserUpdate
from ..api.models.samples import CategoryUpdate, CommentUpdate, QCUpdate
from ..api.models.settings import ClassificationThresholds, SpikeNormaliser, SpikeSpeciesAdd, SpikeSpeciesRemove
from ..api.routes import admin, sample, samples, seqruns, trends
from .auth import api_user
from .config import settings

ANALYSIS_FILES = '/app/analysis-files'


def as_json(value: Any) -> Any:
    """value as the API would send it: dates as ISO strings and ObjectIds as strings"""
    return current_app.json.loads(current_app.json.dumps(value))


def get_samples(sequencing_run_id: Optional[str] = None, view: Optional[str] = None) -> List[Dict[str, Any]]:
    """All samples, or those of one run; view='table' gives only the fields of the samples table"""
    return as_json(samples.samples(sequencing_run_id, view))


def get_sample(sample_id: str) -> Dict[str, Any]:
    return as_json(sample.sample(sample_id))


def get_negative_controls(sample_id: str) -> List[Dict[str, Any]]:
    """The negative controls from the same sequencing run that the sample is compared with"""
    return as_json(sample.negative_controls(sample_id))


def get_classification(sample_id: str) -> Dict[str, Any]:
    """Taxonomic hits flagged against negative controls and spike species"""
    return as_json(sample.classification(sample_id))


def update_sample_qc(sample_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    return as_json(sample.set_qc(sample_id, validated(QCUpdate, data), api_user()))


def update_sample_category(sample_id: str, category: str) -> Dict[str, Any]:
    return as_json(sample.set_category(sample_id, validated(CategoryUpdate, {'category': category}), api_user()))


def update_sample_comment(sample_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    return as_json(sample.add_comments(sample_id, validated(CommentUpdate, data), api_user()))


def mark_sample_species(sample_id: str, species: Iterable[str], flag: Optional[str]) -> Dict[str, Any]:
    """Make the species top hits ('top_hit') or contaminants ('contaminant') of the sample, or neither (None)"""
    return as_json(sample.mark_species(sample_id, species, flag, api_user()))


def get_seqruns() -> List[Dict[str, Any]]:
    return as_json(seqruns.seqruns())


def get_seqrun(seqrun_id: str) -> Optional[Dict[str, Any]]:
    """The sequencing run, or None if there is no such run"""
    try:
        return as_json(seqruns.seqrun(seqrun_id))
    except ApiError as error:
        if error.status_code == 404:
            return None
        raise


def apply_current_settings(seqrun_id: str) -> Dict[str, Any]:
    """Replace the run's frozen spike settings and thresholds with the current ones (admin only)"""
    return as_json(seqruns.apply_current_settings(seqrun_id, api_user()))


def flag_contamination(seqrun_id: str, species_name: str) -> Dict[str, Any]:
    """Flag a species as a contaminant in every sample of the run that has it"""
    return as_json(seqruns.flag_contamination(seqrun_id, species_name, api_user()))


def get_contamination_analysis(seqrun_id: str) -> Dict[str, Any]:
    try:
        return as_json(seqruns.contamination(seqrun_id))
    except ApiError as error:
        return {'message': f'Error analyzing contamination: {error.detail}', 'contaminating_species': []}


def run_analysis(analysis, seqrun_id: str, message: str) -> Dict[str, Any]:
    try:
        return as_json(analysis(seqrun_id))
    except ApiError:
        return {'message': message}


def get_qc_overview(seqrun_id: str) -> Dict[str, Any]:
    return run_analysis(seqruns.qc_overview, seqrun_id, 'Unable to retrieve QC overview data')


def get_read_quality(seqrun_id: str) -> Dict[str, Any]:
    return run_analysis(seqruns.read_quality, seqrun_id, 'Unable to retrieve read quality data')


def get_taxonomic_diversity(seqrun_id: str) -> Dict[str, Any]:
    return run_analysis(seqruns.taxonomic_diversity, seqrun_id, 'Unable to retrieve taxonomic diversity data')


def get_positive_control_validation(seqrun_id: str) -> Dict[str, Any]:
    return run_analysis(seqruns.positive_control_validation, seqrun_id,
                        'Unable to retrieve positive control validation data')


def get_admin_users() -> List[Dict[str, Any]]:
    return as_json(admin.users(api_user()))


def create_admin_user(data: Dict[str, Any]) -> Dict[str, Any]:
    return as_json(admin.create(validated(UserCreate, data), api_user()))


def update_admin_user(user_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    return as_json(admin.update(user_id, validated(UserUpdate, data), api_user()))


def delete_admin_user(user_id: str) -> Dict[str, Any]:
    return as_json(admin.delete(user_id, api_user()))


def get_spike_settings() -> Dict[str, Any]:
    return as_json(admin.spike_settings(api_user()))


def add_spike_species(species: str) -> bool:
    """Whether the species was added, False if it already was a spike species"""
    return admin.add_spike_species_to_settings(validated(SpikeSpeciesAdd, {'species': species}), api_user())['added']


def remove_spike_species(species: List[str]) -> None:
    admin.remove_spike_species_from_settings(validated(SpikeSpeciesRemove, {'species': species}), api_user())


def set_spike_normaliser(normaliser: Optional[str]) -> None:
    admin.set_normaliser(validated(SpikeNormaliser, {'normaliser': normaliser}), api_user())


def set_classification_thresholds(thresholds: Dict[str, float]) -> None:
    admin.set_thresholds(validated(ClassificationThresholds, thresholds), api_user())


def get_trends_data(query_params: Dict[str, str]) -> Dict[str, Any]:
    return as_json(trends.trends(validated(trends.TrendsQuery, query_params)))


# Static file serving functions
def serve_analysis_file(file_path: str):
    """Serve a file from the analysis files directory, and nothing outside it"""
    full_path = safe_join(ANALYSIS_FILES, file_path)
    if not full_path or not os.path.isfile(full_path):
        return jsonify({'error': 'File not found'}), 404
    return send_file(full_path)


def serve_shared_static(filename: str):
    """Serve shared static assets"""
    static_dir = os.path.join(current_app.root_path, 'shared', 'static')
    return send_from_directory(static_dir, filename)


def serve_blueprint_static(blueprint: str, filename: str):
    """Serve blueprint-specific static assets, given as static/..."""
    static_dir = safe_join(current_app.root_path, 'blueprints', blueprint, 'static')
    if not static_dir or not filename.startswith('static/'):
        abort(404)
    return send_from_directory(static_dir, filename.removeprefix('static/'))


def get_analysis_path(data: Dict[str, Any]) -> str:
    """Get the correct analysis results path based on pipeline_software (works for both samples and seqruns)"""

    pipeline_software = data.get('pipeline_software', 'trana')
    analysis_path = settings.analysis_results_paths.get(pipeline_software,
                                                       settings.analysis_results_paths['trana'])

    if analysis_path.startswith('/app/analysis-files/'):
        result_path = analysis_path[len('/app/analysis-files/'):]
    else:
        # Fallback for unexpected paths
        result_path = 'results/trana' if pipeline_software == 'trana' else f'results/{pipeline_software}'

    return result_path
