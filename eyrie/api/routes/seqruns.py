from flask import Blueprint
from pydantic import BaseModel

from eyrie.api.http import HTTPException, body
from typing import List, Dict, Any
import json
from eyrie.api.database.sample_operations import (
    flag_contaminant, get_all_samples, get_contamination_analysis,
    get_qc_overview_analysis, get_read_quality_analysis, get_taxonomic_diversity_analysis,
    get_positive_control_validation
)
from eyrie.api.database.seqrun_operations import upsert_seqrun, find_seqrun, get_all_seqruns
from eyrie.api.database.review_operations import reset_changed_comparisons, run_comparisons
from eyrie.api.database.settings_operations import apply_current_settings_to_run, emuse_version, get_run_settings, settings_for_run
from eyrie.api.models.seqruns import SeqrunCreate
from eyrie.api.routes.auth import ADMIN, UPLOADER, admin_required, require, login_required, uploader_required
from eyrie.api.utils.classification import current_flags, detected_spike, obsolete_flags, sample_hits
from eyrie.api.utils.json_encoder import JSONEncoder

bp = Blueprint('seqruns', __name__, url_prefix='/seqruns')


class ContaminantFlag(BaseModel):
    species_name: str


def get_seqrun_samples(seqrun_id: str) -> List[Dict[str, Any]]:
    """Get all samples for a specific sequencing run"""
    all_samples = get_all_samples()
    seqrun_samples = [sample for sample in all_samples if sample.get('sequencing_run_id') == seqrun_id]
    return seqrun_samples

def calculate_seqrun_stats(samples: List[Dict[str, Any]], spike_species: List[str]) -> Dict[str, int]:
    """Calculate statistics for a sequencing run"""
    total_samples = len(samples)
    approved_samples = sum(1 for sample in samples if sample.get('qc') == 'passed')
    failed_samples = sum(1 for sample in samples if sample.get('qc') == 'failed')
    unprocessed_samples = sum(1 for sample in samples if sample.get('qc') not in ('passed', 'failed'))
    true_hits = sum(1 for sample in samples if current_flags(sample, 'flagged_top_hits'))
    obsolete_flag_samples = sum(1 for sample in samples if obsolete_flags(sample))
    for sample in samples:
        sample['spike'] = detected_spike(sample, spike_species)
    spikes_detected = sum(1 for sample in samples if sample['spike'])

    return {
        'total_samples': total_samples,
        'approved_samples': approved_samples,
        'failed_samples': failed_samples,
        'unprocessed_samples': unprocessed_samples,
        'true_hits': true_hits,
        'obsolete_flag_samples': obsolete_flag_samples,
        'spikes_detected': spikes_detected
    }

def seqruns():
    """Get list of all sequencing runs"""
    try:
        # Get all samples to correlate with sequencing runs
        all_samples = get_all_samples()

        # Group samples by sequencing run ID from samples
        sample_data = {}
        sample_seqrun_ids = set()
        for sample in all_samples:
            seqrun_id = sample.get('sequencing_run_id')
            if seqrun_id:
                sample_seqrun_ids.add(seqrun_id)
                if seqrun_id not in sample_data:
                    sample_data[seqrun_id] = []
                sample_data[seqrun_id].append(sample)

        all_seqrun_ids = sample_seqrun_ids

        # Get seqrun metadata from MongoDB collection for richer data
        all_seqrun_docs = get_all_seqruns()
        seqruns_dict = {doc.get('sequencing_run_id'): doc for doc in all_seqrun_docs}

        # Build sequencing run data
        run_settings = get_run_settings(all_seqrun_ids)
        seqruns = []
        for seqrun_id in all_seqrun_ids:
            samples = sample_data.get(seqrun_id, [])
            stats = calculate_seqrun_stats(samples, run_settings[seqrun_id]['species'])

            first_sample = samples[0] if samples else None
            created_date = first_sample.get('created_date') if first_sample else None

            # Get seqrun document if available
            seqrun_doc = seqruns_dict.get(seqrun_id)

            if seqrun_doc and isinstance(seqrun_doc, dict):
                # Extract metadata from nested structure for compatibility
                sequencing_metadata = seqrun_doc.get('sequencing_metadata', {})
                if not isinstance(sequencing_metadata, dict):
                    sequencing_metadata = {}

                seqrun_data = {
                    'sequencing_run_id': seqrun_id,
                    'created_date': seqrun_doc.get('created_date', created_date),
                    'pipeline_status': 'completed',
                    'pipeline_software': seqrun_doc.get('pipeline_software'),
                    'exp_start_time': sequencing_metadata.get('exp_start_time'),
                    'device_id': sequencing_metadata.get('device_id'),
                    'flow_cell_id': sequencing_metadata.get('flow_cell_id'),
                    'hostname': sequencing_metadata.get('hostname'),
                    **stats
                }
            else:
                # Fallback for seqruns without metadata documents
                seqrun_data = {
                    'sequencing_run_id': seqrun_id,
                    'created_date': created_date,
                    'pipeline_status': 'completed',
                    **stats
                }

            seqruns.append(seqrun_data)

        # Sort by sequencing run ID (most recent first)
        seqruns.sort(key=lambda x: x.get('sequencing_run_id'), reverse=True)

        return json.loads(JSONEncoder().encode(seqruns))

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@bp.get("")
@login_required
def get_sequencing_runs(current_user: dict):
    return seqruns()


def seqrun(seqrun_id: str):
    """Get details for a specific sequencing run"""
    try:
        # First try to get seqrun from MongoDB collection
        seqrun_doc = find_seqrun(seqrun_id)

        # Get samples for this sequencing run
        samples = get_seqrun_samples(seqrun_id)

        if not samples and not seqrun_doc:
            raise HTTPException(status_code=404, detail=f"Sequencing run not found: {seqrun_id}")

        # Calculate stats from samples
        settings = settings_for_run(seqrun_id)
        stats = calculate_seqrun_stats(samples, settings['species'])

        if seqrun_doc and isinstance(seqrun_doc, dict):
            # Use seqrun data from MongoDB collection
            # Extract sequencing metadata for compatibility
            sequencing_metadata = seqrun_doc.get('sequencing_metadata', {})
            if not isinstance(sequencing_metadata, dict):
                sequencing_metadata = {}

            seqrun = {
                'sequencing_run_id': seqrun_doc.get('sequencing_run_id', seqrun_id),
                'exp_start_time': sequencing_metadata.get('exp_start_time'),
                'created_date': seqrun_doc.get('created_date'),
                'pipeline_status': 'completed',
                'pipeline_software': seqrun_doc.get('pipeline_software'),
                'pipeline_files': seqrun_doc.get('pipeline_files', {}),
                'pipeline_parameters': seqrun_doc.get('pipeline_parameters'),
                'execution_trace': seqrun_doc.get('execution_trace'),
                'software_versions': seqrun_doc.get('software_versions'),
                'device_id': sequencing_metadata.get('device_id'),
                'flow_cell_id': sequencing_metadata.get('flow_cell_id'),
                'hostname': sequencing_metadata.get('hostname'),
                'protocol_group_id': sequencing_metadata.get('protocol_group_id'),
                'sequencing_metadata': sequencing_metadata,
                'samples': samples,
                **stats
            }
        else:
            first_sample = samples[0] if samples else {}
            seqrun = {
                'sequencing_run_id': seqrun_id,
                'created_date': first_sample.get('created_date'),
                'pipeline_status': 'completed',
                'samples': samples,
                **stats
            }
        seqrun['classification_settings'] = {**settings, 'installed_emuse_version': emuse_version()}

        return json.loads(JSONEncoder().encode(seqrun))

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@bp.get("/<seqrun_id>")
@login_required
def get_sequencing_run(seqrun_id: str, current_user: dict):
    return seqrun(seqrun_id)


def apply_current_settings(seqrun_id: str, current_user: dict):
    """Replace the run's frozen spike settings and thresholds with the current ones (admin only)"""
    require(current_user, ADMIN)
    before = run_comparisons(seqrun_id)
    if not apply_current_settings_to_run(seqrun_id, current_user['username']):
        raise HTTPException(status_code=404, detail=f"Sequencing run not found: {seqrun_id}")
    resets = reset_changed_comparisons(seqrun_id, before, current_user, "the run's current settings were applied")
    return {'success': True, 'comparison_qc_resets': resets}


@bp.post("/<seqrun_id>/classification-settings/apply")
@admin_required
def apply_classification_settings(seqrun_id: str, current_user: dict):
    return apply_current_settings(seqrun_id, current_user)


@bp.put("/<seqrun_id>")
@uploader_required
def upsert_sequencing_run(seqrun_id: str, current_user: dict):
    """Create or update sequencing run data (requires admin or uploader role)"""
    seqrun_data = body(SeqrunCreate)
    try:
        # Ensure the seqrun_id in URL matches the data
        if seqrun_data.sequencing_run_id != seqrun_id:
            raise HTTPException(status_code=400, detail="Sequencing run ID mismatch")

        # Convert Pydantic model to dict with proper nested serialization
        seqrun_dict = seqrun_data.dict(by_alias=True, exclude_unset=False)
        result_id, was_created = upsert_seqrun(seqrun_dict)

        status_code = 201 if was_created else 200
        action = "created" if was_created else "updated"

        return {"message": f"Sequencing run {action} successfully", "id": result_id}

    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


def contamination(seqrun_id: str):
    """Get contamination analysis for a specific sequencing run"""
    try:
        contamination_data = get_contamination_analysis(seqrun_id)
        return json.loads(JSONEncoder().encode(contamination_data))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@bp.get("/<seqrun_id>/contamination")
@login_required
def get_seqrun_contamination_analysis(seqrun_id: str, current_user: dict):
    return contamination(seqrun_id)


def qc_overview(seqrun_id: str):
    """Get QC overview analysis for a specific sequencing run"""
    try:
        qc_data = get_qc_overview_analysis(seqrun_id)
        return json.loads(JSONEncoder().encode(qc_data))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@bp.get("/<seqrun_id>/qc/overview")
@login_required
def get_seqrun_qc_overview(seqrun_id: str, current_user: dict):
    return qc_overview(seqrun_id)


def read_quality(seqrun_id: str):
    """Get read quality analysis for a specific sequencing run"""
    try:
        quality_data = get_read_quality_analysis(seqrun_id)
        return json.loads(JSONEncoder().encode(quality_data))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@bp.get("/<seqrun_id>/qc/read-quality")
@login_required
def get_seqrun_read_quality(seqrun_id: str, current_user: dict):
    return read_quality(seqrun_id)


def taxonomic_diversity(seqrun_id: str):
    """Get taxonomic diversity analysis for a specific sequencing run"""
    try:
        diversity_data = get_taxonomic_diversity_analysis(seqrun_id)
        return json.loads(JSONEncoder().encode(diversity_data))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@bp.get("/<seqrun_id>/qc/taxonomic-diversity")
@login_required
def get_seqrun_taxonomic_diversity(seqrun_id: str, current_user: dict):
    return taxonomic_diversity(seqrun_id)


def positive_control_validation(seqrun_id: str):
    """Get positive control validation for a specific sequencing run"""
    try:
        validation_data = get_positive_control_validation(seqrun_id)
        return json.loads(JSONEncoder().encode(validation_data))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@bp.get("/<seqrun_id>/qc/positive-controls")
@login_required
def get_seqrun_positive_control_validation(seqrun_id: str, current_user: dict):
    return positive_control_validation(seqrun_id)


def flag_contamination(seqrun_id: str, species_name: str, current_user: dict):
    """Flag a species as contamination across all samples in the sequencing run (requires admin or uploader role)"""
    require(current_user, UPLOADER)
    try:
        # Get all samples in this sequencing run
        all_samples = get_all_samples()
        seqrun_samples = [sample for sample in all_samples if sample.get('sequencing_run_id') == seqrun_id]

        if not seqrun_samples:
            raise HTTPException(status_code=404, detail=f"No samples found for sequencing run: {seqrun_id}")

        flagged_count = 0

        # Process each sample in the sequencing run
        for sample in seqrun_samples:
            sample_id = sample.get('sample_id')
            if not sample_id:
                continue

            # Look for the species in the taxonomic hits
            species_found = False
            for hit in sample_hits(sample):
                if (hit.get('species') or '').strip() == species_name.strip():
                    species_found = True
                    break

            if species_found and flag_contaminant(sample_id, species_name, current_user):
                flagged_count += 1

        return {
            "message": f"Successfully flagged '{species_name}' as contamination in {flagged_count} sample(s)",
            "flagged_samples": flagged_count,
            "total_samples": len(seqrun_samples),
            "species_name": species_name,
            "seqrun_id": seqrun_id
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@bp.post("/<seqrun_id>/flag-contamination")
@uploader_required
def flag_species_as_contamination(seqrun_id: str, current_user: dict):
    species_name = body(ContaminantFlag).species_name
    return flag_contamination(seqrun_id, species_name, current_user)
