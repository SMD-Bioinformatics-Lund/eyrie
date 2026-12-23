from flask import Blueprint
from pymongo.errors import DuplicateKeyError

from ..http import HTTPException, body
from ..models.auth import UserCreate, UserUpdate
from ..models.settings import ClassificationThresholds, SpikeNormaliser, SpikeSettings, SpikeSpeciesAdd, SpikeSpeciesRemove
from ..database.user_operations import get_all_users, create_user, update_user, delete_user, user_exists
from ..database.settings_operations import (
    add_spike_species, get_spike_settings, remove_spike_species, set_classification_thresholds, set_spike_normaliser,
    update_spike_settings
)
from .auth import admin_required
from ..utils.json_encoder import JSONEncoder
import json

bp = Blueprint('admin', __name__, url_prefix='/admin')

@bp.get("/users")
@admin_required
def get_users(current_user: dict):
    try:
        users = get_all_users()
        return json.loads(JSONEncoder().encode(users))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@bp.post("/users")
@admin_required
def create_new_user(current_user: dict):
    user_data = body(UserCreate)
    try:
        if not user_data.username or not user_data.email or not user_data.password:
            raise HTTPException(status_code=400, detail="Username, email, and password are required")

        if user_data.role not in ['user', 'admin', 'uploader']:
            raise HTTPException(status_code=400, detail="Invalid role")

        if user_exists(username=user_data.username):
            raise HTTPException(status_code=400, detail="Username already exists")

        if user_exists(email=user_data.email):
            raise HTTPException(status_code=400, detail="Email already exists")

        user = create_user(user_data)
        return {'success': True, 'user': user}

    except HTTPException:
        raise
    except DuplicateKeyError:
        raise HTTPException(status_code=400, detail="Username already exists")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@bp.put("/users/<user_id>")
@admin_required
def update_existing_user(user_id: str, current_user: dict):
    user_data = body(UserUpdate)
    try:
        update_data = {}
        if user_data.email is not None:
            update_data['email'] = user_data.email
        if user_data.full_name is not None:
            update_data['full_name'] = user_data.full_name.strip() or None
        if user_data.role is not None:
            if user_data.role not in ['user', 'admin', 'uploader']:
                raise HTTPException(status_code=400, detail="Invalid role")
            update_data['role'] = user_data.role
        if user_data.is_active is not None:
            update_data['is_active'] = user_data.is_active
        if user_data.password:
            update_data['password'] = user_data.password

        success = update_user(user_id, update_data)
        if not success:
            raise HTTPException(status_code=404, detail="User not found")

        return {'success': True}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@bp.delete("/users/<user_id>")
@admin_required
def delete_existing_user(user_id: str, current_user: dict):
    try:
        if str(current_user['_id']) == user_id:
            raise HTTPException(status_code=400, detail="Cannot delete your own account")

        success = delete_user(user_id)
        if not success:
            raise HTTPException(status_code=404, detail="User not found")

        return {'success': True}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@bp.get("/settings/spike-species")
@admin_required
def get_spike_species(current_user: dict):
    try:
        return get_spike_settings()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@bp.put("/settings/spike-species")
@admin_required
def update_spike_species(current_user: dict):
    settings = body(SpikeSettings)
    try:
        update_spike_settings(settings.species, settings.normaliser)
        return {'success': True}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@bp.post("/settings/spike-species/add")
@admin_required
def add_spike(current_user: dict):
    data = body(SpikeSpeciesAdd)
    try:
        return {'added': add_spike_species(data.species)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@bp.post("/settings/spike-species/remove")
@admin_required
def remove_spikes(current_user: dict):
    data = body(SpikeSpeciesRemove)
    try:
        remove_spike_species(data.species)
        return {'success': True}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@bp.put("/settings/spike-species/normaliser")
@admin_required
def update_spike_normaliser(current_user: dict):
    data = body(SpikeNormaliser)
    try:
        updated = set_spike_normaliser(data.normaliser)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    if not updated:
        raise HTTPException(status_code=400, detail="The normalising species must be a spike species")
    return {'success': True}

@bp.put("/settings/spike-species/thresholds")
@admin_required
def update_classification_thresholds(current_user: dict):
    data = body(ClassificationThresholds)
    try:
        set_classification_thresholds(data.enrichment_fold, data.low_abundance_cutoff)
        return {'success': True}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
