"""Reset QC on reviewed samples whose negative control comparison changes."""

from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional

from pymongo import UpdateOne

from .async_sample_operations import add_qc_comment, find_negative_controls_by_run_id, review_entry
from .async_settings_operations import settings_for_run
from .utils import get_db_connection
from ..utils.classification import classify_sample, comparison_signature

NEGATIVE_CONTROL = 'negative control'


def is_negative_control(sample: Optional[Dict[str, Any]]) -> bool:
    return bool(sample) and (sample.get('metadata') or {}).get('sample_type') == NEGATIVE_CONTROL


async def run_comparisons(run_id: Optional[str], exclude: Iterable[str] = ()) -> Dict[str, Any]:
    """The negative control comparison of each reviewed sample in the run, by sample ID."""
    if not run_id:
        return {}
    async with get_db_connection() as db:
        samples = await db.samples.find(
            {'sequencing_run_id': run_id, 'qc': {'$nin': ['unprocessed', None]}, 'sample_id': {'$nin': list(exclude)}},
            {'sample_id': 1, 'sample_name': 1, 'classification': 1, 'qc': 1, 'comments': 1, 'taxonomic_data.hits': 1},
        ).to_list(length=None)
    if not samples:
        return {}
    settings = await settings_for_run(run_id)
    controls: Dict[Optional[str], List[Dict[str, Any]]] = {}
    comparisons = {}
    for sample in samples:
        kind = sample.get('classification')
        if kind not in controls:
            controls[kind] = await find_negative_controls_by_run_id(run_id, kind)
        comparisons[sample['sample_id']] = {
            'qc': sample['qc'],
            'comments': sample.get('comments'),
            'signature': comparison_signature(classify_sample(sample, controls[kind], settings)),
        }
    return comparisons


async def reset_changed_comparisons(run_id: Optional[str], before: Dict[str, Any], user: Dict[str, Any], why: str) -> List[str]:
    """Reset QC on the samples whose comparison differs from before, noting why. Returns their sample IDs."""
    after = await run_comparisons(run_id)
    changed = [
        (sample_id, was) for sample_id, was in before.items()
        if sample_id in after and after[sample_id]['qc'] == was['qc'] and after[sample_id]['signature'] != was['signature']
    ]
    if not changed:
        return []
    now = datetime.now()
    comment = {'user': user['username'], 'timestamp': now.isoformat(), 'comment': f'QC reset because the negative control comparison changed: {why}'}
    updates = []
    for sample_id, was in changed:
        update: Dict[str, Any] = {
            '$set': {'qc': 'unprocessed', 'updated_date': now},
            '$push': {'qc_history': review_entry(user, status='unprocessed', reason='comparison changed')},
        }
        add_qc_comment(update, after[sample_id]['comments'], comment)
        updates.append(UpdateOne({'sample_id': sample_id, 'qc': was['qc']}, update))
    async with get_db_connection() as db:
        await db.samples.bulk_write(updates, ordered=False)
    return [sample_id for sample_id, _ in changed]
