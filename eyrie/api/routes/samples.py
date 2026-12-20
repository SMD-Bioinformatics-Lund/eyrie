from typing import Optional
from flask import Blueprint
from pydantic import BaseModel

from eyrie.api.http import HTTPException, body, query
from eyrie.api.models.samples import SampleCreate
from eyrie.api.database.sample_operations import (
    get_all_samples, create_sample
)
from eyrie.api.database.settings_operations import current_run_settings, freeze_run_settings, get_run_settings
from eyrie.api.routes.auth import login_required, uploader_required
from eyrie.api.utils.classification import detected_spike
from eyrie.api.utils.json_encoder import JSONEncoder
import json

bp = Blueprint('samples', __name__, url_prefix='/samples')


class SamplesQuery(BaseModel):
    sequencing_run_id: Optional[str] = None
    view: Optional[str] = None

def samples(sequencing_run_id: Optional[str] = None, view: Optional[str] = None):
    """All samples, or those of one run; view=table returns only the fields used by the samples table"""
    try:
        samples = get_all_samples(sequencing_run_id, table_fields=view == 'table')
        run_settings = get_run_settings(sample.get('sequencing_run_id') for sample in samples)
        default = current_run_settings()
        for sample in samples:
            sample['spike'] = detected_spike(sample, run_settings.get(sample.get('sequencing_run_id'), default)['species'])
        return json.loads(JSONEncoder().encode(samples))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@bp.get("")
@login_required
def get_samples(current_user: dict):
    params = query(SamplesQuery)
    return samples(params.sequencing_run_id, params.view)


@bp.post("")
@uploader_required
def create_new_sample(current_user: dict):
    """Create a new sample (requires admin or uploader role)"""
    sample_data = body(SampleCreate)
    try:
        sample_dict = sample_data.dict(exclude_unset=False, exclude_none=False)
        sample_id = create_sample(sample_dict)
        freeze_run_settings([sample_dict.get('sequencing_run_id')])
        return {
            "message": f"Sample '{sample_data.sample_id}' created successfully",
            "sample_id": sample_data.sample_id,
            "database_id": sample_id
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
