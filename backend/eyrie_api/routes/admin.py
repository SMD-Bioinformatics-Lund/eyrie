from fastapi import APIRouter, HTTPException, Depends
from ..models.auth import UserCreate, UserUpdate
from ..models.settings import ClassificationThresholds, SpikeNormaliser, SpikeSettings, SpikeSpeciesAdd, SpikeSpeciesRemove
from ..database.async_user_operations import get_all_users, create_user, update_user, delete_user, user_exists
from ..database.async_settings_operations import (
    add_spike_species, get_spike_settings, remove_spike_species, set_classification_thresholds, set_spike_normaliser,
    update_spike_settings
)
from .auth import require_admin
from ..utils.json_encoder import JSONEncoder
import json

router = APIRouter(prefix="/admin", tags=["admin"])

@router.get("/users")
async def get_users(current_user: dict = Depends(require_admin)):
    try:
        users = await get_all_users()
        return json.loads(JSONEncoder().encode(users))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/users")
async def create_new_user(user_data: UserCreate, current_user: dict = Depends(require_admin)):
    try:
        if not user_data.username or not user_data.email or not user_data.password:
            raise HTTPException(status_code=400, detail="Username, email, and password are required")

        if user_data.role not in ['user', 'admin', 'uploader']:
            raise HTTPException(status_code=400, detail="Invalid role")

        if await user_exists(username=user_data.username):
            raise HTTPException(status_code=400, detail="Username already exists")

        if await user_exists(email=user_data.email):
            raise HTTPException(status_code=400, detail="Email already exists")

        user = await create_user(user_data)
        return {'success': True, 'user': user}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.put("/users/{user_id}")
async def update_existing_user(user_id: str, user_data: UserUpdate, current_user: dict = Depends(require_admin)):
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

        success = await update_user(user_id, update_data)
        if not success:
            raise HTTPException(status_code=404, detail="User not found")

        return {'success': True}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.delete("/users/{user_id}")
async def delete_existing_user(user_id: str, current_user: dict = Depends(require_admin)):
    try:
        if str(current_user['_id']) == user_id:
            raise HTTPException(status_code=400, detail="Cannot delete your own account")

        success = await delete_user(user_id)
        if not success:
            raise HTTPException(status_code=404, detail="User not found")

        return {'success': True}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/settings/spike-species")
async def get_spike_species(current_user: dict = Depends(require_admin)):
    try:
        return await get_spike_settings()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.put("/settings/spike-species")
async def update_spike_species(settings: SpikeSettings, current_user: dict = Depends(require_admin)):
    try:
        await update_spike_settings(settings.species, settings.normaliser)
        return {'success': True}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/settings/spike-species/add")
async def add_spike(data: SpikeSpeciesAdd, current_user: dict = Depends(require_admin)):
    try:
        return {'added': await add_spike_species(data.species)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/settings/spike-species/remove")
async def remove_spikes(data: SpikeSpeciesRemove, current_user: dict = Depends(require_admin)):
    try:
        await remove_spike_species(data.species)
        return {'success': True}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.put("/settings/spike-species/normaliser")
async def update_spike_normaliser(data: SpikeNormaliser, current_user: dict = Depends(require_admin)):
    try:
        updated = await set_spike_normaliser(data.normaliser)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    if not updated:
        raise HTTPException(status_code=400, detail="The normalising species must be a spike species")
    return {'success': True}

@router.put("/settings/spike-species/thresholds")
async def update_classification_thresholds(data: ClassificationThresholds, current_user: dict = Depends(require_admin)):
    try:
        await set_classification_thresholds(data.enrichment_fold, data.low_abundance_cutoff)
        return {'success': True}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
