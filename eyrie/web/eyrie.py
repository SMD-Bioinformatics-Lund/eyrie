"""
The pages' client for the API, which runs in the same app
"""
import os
import requests
from .api_client import INTERNAL_API_URL, api
import urllib.parse
from typing import Dict, Any, Optional, List
from functools import wraps
from requests.structures import CaseInsensitiveDict

from flask import jsonify, send_file, current_app, send_from_directory, request, abort
from werkzeug.utils import safe_join

from .config import settings

ANALYSIS_FILES = '/app/analysis-files'


backend_url: str = INTERNAL_API_URL

JWT_COOKIE_NAME = 'eyrie_jwt'


def api_authentication(func):
    """
    Decorator for API functions that adds authentication headers.
    Gets JWT token from cookie instead of session.
    Catches 401 errors from the backend and triggers Flask's 401 handler.
    """
    @wraps(func)
    def wrapper(*args, **kwargs):
        # Get backend token from JWT cookie
        backend_token = request.cookies.get(JWT_COOKIE_NAME)
        if not backend_token:
            abort(401)

        # Create headers dictionary
        headers = CaseInsensitiveDict()
        headers['Accept'] = 'application/json'
        headers['Content-Type'] = 'application/json'
        headers['Authorization'] = f'Bearer {backend_token}'

        # Add headers as first argument and catch 401 errors
        try:
            return func(headers, *args, **kwargs)
        except requests.HTTPError as e:
            if e.response is not None and e.response.status_code == 401:
                abort(401)
            raise

    return wrapper


@api_authentication
def get_current_user_from_backend(headers: CaseInsensitiveDict) -> Dict[str, Any]:
    """Get current user info from backend API"""
    url = f"{backend_url}/api/auth/current-user"
    resp = api.get(url, headers=headers, timeout=10)
    resp.raise_for_status()
    return resp.json()


@api_authentication
def get_samples_from_backend(headers: CaseInsensitiveDict, **params) -> Dict[str, Any]:
    """Get samples from backend API, e.g. view='table' or sequencing_run_id='...'"""
    url = f"{backend_url}/api/samples"
    resp = api.get(url, headers=headers, params=params, timeout=10)
    resp.raise_for_status()
    return resp.json()


@api_authentication
def create_sample(headers: CaseInsensitiveDict, data: Dict[str, Any]) -> Dict[str, Any]:
    """Create a new sample"""
    url = f"{backend_url}/api/samples"
    resp = api.post(url, headers=headers, json=data, timeout=10)
    resp.raise_for_status()
    return resp.json()


@api_authentication
def get_sample_from_backend(headers: CaseInsensitiveDict, sample_id: str) -> Dict[str, Any]:
    """Get specific sample from backend API"""
    url = f"{backend_url}/api/sample/{sample_id}"
    resp = api.get(url, headers=headers, timeout=10)
    resp.raise_for_status()
    return resp.json()


@api_authentication
def get_seqrun_from_backend(headers: CaseInsensitiveDict, seqrun_id: str) -> Optional[Dict[str, Any]]:
    """Get specific sequencing run from backend API"""
    try:
        url = f"{backend_url}/api/seqruns/{seqrun_id}"
        print(f"🌐 DEBUG: Making API call to: {url}")
        resp = api.get(url, headers=headers, timeout=10)
        print(f"📡 DEBUG: API response status: {resp.status_code}")
        if resp.status_code == 200:
            data = resp.json()
            print(f"✅ DEBUG: API returned data with keys: {list(data.keys())}")
            return data
        elif resp.status_code == 404:
            print(f"❌ DEBUG: API returned 404 - seqrun not found")
            return None
        else:
            print(f"❌ DEBUG: API returned error status: {resp.status_code}")
            print(f"❌ DEBUG: API error response: {resp.text}")
            resp.raise_for_status()
    except Exception as e:
        print(f"❌ DEBUG: API call exception: {type(e).__name__}: {e}")
        return None


@api_authentication
def get_seqruns_from_backend(headers: CaseInsensitiveDict) -> List[Dict[str, Any]]:
    """Get all sequencing runs from backend API"""
    url = f"{backend_url}/api/seqruns"
    resp = api.get(url, headers=headers, timeout=30)
    resp.raise_for_status()
    return resp.json()


@api_authentication
def get_negative_controls_from_backend(headers: CaseInsensitiveDict, sample_id: str) -> List[Dict[str, Any]]:
    """Get negative control samples from the same sequencing run"""
    url = f"{backend_url}/api/sample/{sample_id}/negative-controls"
    resp = api.get(url, headers=headers, timeout=10)
    resp.raise_for_status()
    return resp.json()


@api_authentication
def get_classification_from_backend(headers: CaseInsensitiveDict, sample_id: str) -> Dict[str, Any]:
    """Get taxonomic hits flagged against negative controls and spike species"""
    url = f"{backend_url}/api/sample/{sample_id}/classification"
    resp = api.get(url, headers=headers, timeout=10)
    resp.raise_for_status()
    return resp.json()


@api_authentication
def get_contamination_analysis_from_backend(headers: CaseInsensitiveDict, seqrun_id: str) -> Dict[str, Any]:
    """Get contamination analysis for a specific sequencing run"""
    try:
        url = f"{backend_url}/api/seqruns/{seqrun_id}/contamination"
        resp = api.get(url, headers=headers, timeout=10)
        if resp.status_code == 200:
            data = resp.json()
            return data
        else:
            return {'message': 'Unable to retrieve contamination analysis data', 'contaminating_species': []}
    except Exception as e:
        return {'message': f'Error analyzing contamination: {str(e)}', 'contaminating_species': []}


@api_authentication
def update_sample_qc(headers: CaseInsensitiveDict, sample_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    """Update sample QC status"""
    url = f"{backend_url}/api/sample/{sample_id}/qc"
    resp = api.put(url, headers=headers, json=data, timeout=10)
    resp.raise_for_status()
    return resp.json()


@api_authentication
def update_sample_category(headers: CaseInsensitiveDict, sample_id: str, category: str) -> Dict[str, Any]:
    """Update sample category"""
    url = f"{backend_url}/api/sample/{sample_id}/category"
    resp = api.put(url, headers=headers, json={'category': category}, timeout=10)
    resp.raise_for_status()
    return resp.json()


@api_authentication
def update_sample_comment(headers: CaseInsensitiveDict, sample_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    """Update sample comment"""
    url = f"{backend_url}/api/sample/{sample_id}/comment"
    resp = api.put(url, headers=headers, json=data, timeout=10)
    resp.raise_for_status()
    return resp.json()


@api_authentication
def update_sample_species_flags(headers: CaseInsensitiveDict, sample_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    """Update sample species flags"""
    url = f"{backend_url}/api/sample/{sample_id}/species-flags"
    resp = api.put(url, headers=headers, json=data, timeout=10)
    resp.raise_for_status()
    return resp.json()


@api_authentication
def get_admin_users(headers: CaseInsensitiveDict) -> Dict[str, Any]:
    """Get admin users from backend API"""
    url = f"{backend_url}/api/admin/users"
    resp = api.get(url, headers=headers, timeout=10)
    resp.raise_for_status()
    return resp.json()


@api_authentication
def create_admin_user(headers: CaseInsensitiveDict, data: Dict[str, Any]) -> Dict[str, Any]:
    """Create admin user"""
    url = f"{backend_url}/api/admin/users"
    resp = api.post(url, headers=headers, json=data, timeout=10)
    resp.raise_for_status()
    return resp.json()


@api_authentication
def update_admin_user(headers: CaseInsensitiveDict, user_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    """Update admin user"""
    url = f"{backend_url}/api/admin/users/{user_id}"
    resp = api.put(url, headers=headers, json=data, timeout=10)
    resp.raise_for_status()
    return resp.json()


@api_authentication
def delete_admin_user(headers: CaseInsensitiveDict, user_id: str) -> Dict[str, Any]:
    """Delete admin user"""
    url = f"{backend_url}/api/admin/users/{user_id}"
    resp = api.delete(url, headers=headers, timeout=10)
    resp.raise_for_status()
    return resp.json()


@api_authentication
def get_trends_data(headers: CaseInsensitiveDict, query_params: Dict[str, str]) -> Dict[str, Any]:
    """Get trends data from backend API"""
    query_string = urllib.parse.urlencode(query_params)
    url = f"{backend_url}/api/trends/data?{query_string}"
    resp = api.get(url, headers=headers, timeout=10)
    resp.raise_for_status()
    return resp.json()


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


# Health check functions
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


@api_authentication
def get_qc_overview_from_backend(headers: CaseInsensitiveDict, seqrun_id: str) -> Dict[str, Any]:
    """Get QC overview analysis for a specific sequencing run"""
    try:
        url = f"{backend_url}/api/seqruns/{seqrun_id}/qc/overview"
        resp = api.get(url, headers=headers, timeout=10)
        if resp.status_code == 200:
            return resp.json()
        return {'message': 'Unable to retrieve QC overview data'}
    except Exception as e:
        return {'message': 'Unable to retrieve QC overview data'}


@api_authentication  
def get_read_quality_from_backend(headers: CaseInsensitiveDict, seqrun_id: str) -> Dict[str, Any]:
    """Get read quality analysis for a specific sequencing run"""
    try:
        url = f"{backend_url}/api/seqruns/{seqrun_id}/qc/read-quality"
        resp = api.get(url, headers=headers, timeout=10)
        if resp.status_code == 200:
            return resp.json()
        return {'message': 'Unable to retrieve read quality data'}
    except Exception as e:
        return {'message': 'Unable to retrieve read quality data'}


@api_authentication
def get_taxonomic_diversity_from_backend(headers: CaseInsensitiveDict, seqrun_id: str) -> Dict[str, Any]:
    """Get taxonomic diversity analysis for a specific sequencing run"""
    try:
        url = f"{backend_url}/api/seqruns/{seqrun_id}/qc/taxonomic-diversity"
        resp = api.get(url, headers=headers, timeout=10)
        if resp.status_code == 200:
            return resp.json()
        return {'message': 'Unable to retrieve taxonomic diversity data'}
    except Exception as e:
        return {'message': 'Unable to retrieve taxonomic diversity data'}


@api_authentication
def get_positive_control_validation_from_backend(headers: CaseInsensitiveDict, seqrun_id: str) -> Dict[str, Any]:
    """Get positive control validation for a specific sequencing run"""
    try:
        url = f"{backend_url}/api/seqruns/{seqrun_id}/qc/positive-controls"
        resp = api.get(url, headers=headers, timeout=10)
        if resp.status_code == 200:
            return resp.json()
        return {'message': 'Unable to retrieve positive control validation data'}
    except Exception as e:
        return {'message': 'Unable to retrieve positive control validation data'}
