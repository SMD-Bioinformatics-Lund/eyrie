import json

from flask import Blueprint
from pydantic import BaseModel

from eyrie.api.http import HTTPException, body, query
from eyrie.api.models.samples import QCUpdate, CommentUpdate, CategoryUpdate, SampleCreate, SampleUpdate, SpeciesFlagsUpdate
from eyrie.api.database.sample_operations import (
    find_sample, update_sample_qc, add_sample_comments, comment_entry, update_sample_category,
    update_sample, upsert_sample, mark_sample_species, update_sample_species_flags,
    find_negative_controls_by_run_id
)
from eyrie.api.database.review_operations import is_negative_control, reset_changed_comparisons, run_comparisons
from eyrie.api.database.settings_operations import freeze_run_settings, settings_for_run
from eyrie.api.routes.auth import ADMIN, admin_required, require, login_required, uploader_required
from eyrie.api.utils.classification import classify_sample, comparison_controls, detected_spike
from eyrie.api.utils.json_encoder import JSONEncoder

bp = Blueprint('sample', __name__, url_prefix='/sample')


class UploadQuery(BaseModel):
    reset_review: bool = False


def run_negative_controls(sample):
    sequencing_run_id = sample.get('sequencing_run_id')
    if not sequencing_run_id:
        return []
    return find_negative_controls_by_run_id(sequencing_run_id, sample.get('classification'))


def sample(sample_id: str):
    try:
        sample = find_sample(sample_id)
        if not sample:
            raise HTTPException(status_code=404, detail="Sample not found")
        sample['spike'] = detected_spike(sample, (settings_for_run(sample.get('sequencing_run_id')))['species'])
        return json.loads(JSONEncoder().encode(sample))
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@bp.get("/<sample_id>")
@login_required
def get_sample(sample_id: str, current_user: dict):
    return sample(sample_id)


@bp.put("/<sample_id>")
@uploader_required
def upsert_sample_endpoint(sample_id: str, current_user: dict):
    """Create a sample, or replace the pipeline results it is sent with, keeping comments, flags, metadata and LIMS ID.
    QC goes back to unprocessed if the species or abundances change. With reset_review, QC status, comments and
    flags are replaced too, and results missing from the upload are removed (requires admin or uploader role)"""
    reset_review = query(UploadQuery).reset_review
    sample_data = body(SampleCreate)
    try:
        if sample_data.sample_id != sample_id:
            raise HTTPException(
                status_code=400, 
                detail="Sample ID in URL must match sample ID in data"
            )

        sample_dict = sample_data.model_dump()
        existing = find_sample(sample_id)
        run_id = sample_dict.get('sequencing_run_id')
        control_changes = is_negative_control(existing or sample_dict)
        before = run_comparisons(run_id, exclude=[sample_id]) if control_changes else {}
        db_id, was_created, qc_reset = upsert_sample(sample_dict, current_user, reset_review)
        freeze_run_settings([run_id])
        why = f"negative control {sample_data.sample_name or sample_id} was {'uploaded' if was_created else 're-uploaded'}"
        comparison_resets = reset_changed_comparisons(run_id, before, current_user, why) if before else []

        action = "created" if was_created else "updated"
        return {
            "message": f"Sample '{sample_id}' {action} successfully",
            "sample_id": sample_id,
            "database_id": db_id,
            "created": was_created,
            "qc_reset": qc_reset,
            "comparison_qc_resets": comparison_resets
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@bp.patch("/<sample_id>")
@uploader_required
def partial_update_sample(sample_id: str, current_user: dict):
    """Partially update a sample (requires admin or uploader role)"""
    sample_data = body(SampleUpdate)
    try:
        update_dict = sample_data.dict(exclude_unset=True)
        if not update_dict:
            raise HTTPException(status_code=400, detail="No data provided for update")

        existing = find_sample(sample_id)
        if not existing:
            raise HTTPException(status_code=404, detail="Sample not found")
        run_id = existing.get('sequencing_run_id')
        control_changes = is_negative_control(existing) or is_negative_control(update_dict)
        before = run_comparisons(run_id, exclude=[sample_id]) if control_changes else {}

        success = update_sample(sample_id, update_dict)
        if not success:
            raise HTTPException(status_code=404, detail="Sample not found")
        why = f"the metadata of {existing.get('sample_name') or sample_id} was changed"
        comparison_resets = reset_changed_comparisons(run_id, before, current_user, why) if before else []

        return {
            "message": f"Sample '{sample_id}' updated successfully",
            "updated_fields": list(update_dict.keys()),
            "comparison_qc_resets": comparison_resets
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

def set_qc(sample_id: str, qc_data: QCUpdate, current_user: dict):
    """Update sample QC status"""
    try:
        if qc_data.qc not in ['passed', 'failed', 'unprocessed']:
            raise HTTPException(status_code=400, detail="Invalid QC status")

        success = update_sample_qc(sample_id, qc_data.qc, qc_data.comment, current_user)
        if not success:
            raise HTTPException(status_code=404, detail="Sample not found")

        response = {'success': True}
        if qc_data.comment:
            response['comment'] = comment_entry(current_user, 'qc', qc_data.comment)
        return response
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@bp.put("/<sample_id>/qc")
@login_required
def update_qc(sample_id: str, current_user: dict):
    qc_data = body(QCUpdate)
    return set_qc(sample_id, qc_data, current_user)


def set_category(sample_id: str, category_data: CategoryUpdate, current_user: dict):
    """Update sample category"""
    require(current_user, ADMIN)
    if not update_sample_category(sample_id, category_data.category):
        raise HTTPException(status_code=404, detail="Sample not found")
    return {'success': True}


@bp.put("/<sample_id>/category")
@admin_required
def update_category(sample_id: str, current_user: dict):
    category_data = body(CategoryUpdate)
    return set_category(sample_id, category_data, current_user)


def add_comments(sample_id: str, comment_data: CommentUpdate, current_user: dict):
    """Add a QC or general comment. qc_comment and other are older ways of adding one of each"""
    try:
        texts = [(comment_data.type, comment_data.comment), ('qc', comment_data.qc_comment), ('general', comment_data.other)]
        entries = [comment_entry(current_user, kind, text.strip()) for kind, text in texts if text and text.strip()]
        if not add_sample_comments(sample_id, entries):
            raise HTTPException(status_code=404, detail="Sample not found")
        return {'success': True, 'comments': entries}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@bp.put("/<sample_id>/comment")
@login_required
def update_comment(sample_id: str, current_user: dict):
    comment_data = body(CommentUpdate)
    return add_comments(sample_id, comment_data, current_user)


def set_species_flags(sample_id: str, species_flags_data: SpeciesFlagsUpdate, current_user: dict):
    """Update sample species flags (contaminants and/or top hits)"""
    try:
        success = update_sample_species_flags(
            sample_id,
            current_user,
            species_flags_data.flagged_contaminants,
            species_flags_data.flagged_top_hits
        )
        if not success:
            raise HTTPException(status_code=404, detail="Sample not found")

        return {'success': True}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@bp.put("/<sample_id>/species-flags")
@login_required
def update_species_flags(sample_id: str, current_user: dict):
    species_flags_data = body(SpeciesFlagsUpdate)
    return set_species_flags(sample_id, species_flags_data, current_user)


def mark_species(sample_id: str, species, flag, current_user: dict):
    """Make the species top hits ('top_hit') or contaminants ('contaminant'), or neither (None)"""
    try:
        if not mark_sample_species(sample_id, species, flag, current_user):
            raise HTTPException(status_code=404, detail="Sample not found")
        return {'success': True}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


def negative_controls(sample_id: str):
    """Get the negative controls from the same sequencing run that the sample is compared with"""
    try:
        # First, get the main sample to find its sequencing_run_id
        sample = find_sample(sample_id)
        if not sample:
            raise HTTPException(status_code=404, detail="Sample not found")

        controls, _ = comparison_controls(sample, run_negative_controls(sample))
        return json.loads(JSONEncoder().encode(controls))
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@bp.get("/<sample_id>/negative-controls")
@login_required
def get_negative_controls(sample_id: str, current_user: dict):
    return negative_controls(sample_id)


def classification(sample_id: str):
    """Get taxonomic hits flagged against the run's negative controls and spike species"""
    try:
        sample = find_sample(sample_id)
        if not sample:
            raise HTTPException(status_code=404, detail="Sample not found")

        classification = classify_sample(sample, run_negative_controls(sample), settings_for_run(sample.get('sequencing_run_id')))

        return json.loads(JSONEncoder().encode(classification))
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@bp.get("/<sample_id>/classification")
@login_required
def get_classification(sample_id: str, current_user: dict):
    return classification(sample_id)
