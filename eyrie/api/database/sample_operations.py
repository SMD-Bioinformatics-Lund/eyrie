"""Sample database operations."""

import math
from datetime import datetime
from typing import Callable, Dict, Any, Iterable, List, Tuple, Optional

from pymongo import UpdateOne
from pymongo.errors import DuplicateKeyError

from .utils import get_db_connection
from ..utils.comments import normalised_comments
from ..utils.classification import has_analysis, relative_abundance, sample_hits, species_key


TABLE_FIELDS = [
    'sample_id', 'sample_name', 'lims_id', 'sequencing_run_id', 'classification', 'qc', 'metadata',
    'comments', 'flagged_top_hits', 'flagged_contaminants', 'created_date', 'updated_date',
    'nanoplot.processed.nanostats', 'nanoplot.unprocessed.nanostats', 'taxonomic_data.hits.species',
    'taxonomic_data.hits.abundance', 'taxonomic_data.hits.relative_abundance', 'species_flag_history',
]
TABLE_PROJECTION = {**{field: 1 for field in TABLE_FIELDS}, 'qc_history': {'$slice': -1}}


def get_all_samples(sequencing_run_id: Optional[str] = None, table_fields: bool = False) -> List[Dict[str, Any]]:
    """Get all samples, optionally for one sequencing run and only the samples table fields."""
    query = {'sequencing_run_id': sequencing_run_id} if sequencing_run_id else {}
    projection = TABLE_PROJECTION if table_fields else None
    with get_db_connection() as db:
        cursor = db.samples.find(query, projection)
        return cursor.to_list(length=None)


def find_sample(sample_id: str) -> Optional[Dict[str, Any]]:
    """Find sample by sample_id."""
    with get_db_connection() as db:
        return db.samples.find_one({'sample_id': sample_id})


def create_sample(sample_data: Dict[str, Any]) -> str:
    """Create a new sample."""
    with get_db_connection() as db:
        existing = db.samples.find_one({'sample_id': sample_data['sample_id']})
        if existing:
            raise ValueError(f"Sample with ID '{sample_data['sample_id']}' already exists")

        now = datetime.now()
        sample_data['comments'] = normalised_comments(sample_data.get('comments'), now)
        sample_data['created_date'] = now
        sample_data['updated_date'] = now

        try:
            result = db.samples.insert_one(sample_data)
        except DuplicateKeyError:
            raise ValueError(f"Sample with ID '{sample_data['sample_id']}' already exists")
        return str(result.inserted_id)


def update_sample(sample_id: str, update_data: Dict[str, Any]) -> bool:
    """Update an existing sample."""
    with get_db_connection() as db:
        filtered_data = {k: v for k, v in update_data.items() if v is not None}

        if not filtered_data:
            return False

        filtered_data['updated_date'] = datetime.now()

        result = db.samples.update_one(
            {'sample_id': sample_id},
            {'$set': filtered_data}
        )
        return result.matched_count > 0


REVIEW_FIELDS = {'qc', 'comments', 'flagged_top_hits', 'flagged_contaminants'}
KEPT_ON_REUPLOAD = REVIEW_FIELDS | {'metadata', 'lims_id'}
MERGED_ON_REUPLOAD = {'files', 'nanoplot'}
FLAG_FIELDS = {'flagged_top_hits': 'top_hit', 'flagged_contaminants': 'contaminant'}


def review_entry(user: Dict[str, Any], **fields: Any) -> Dict[str, Any]:
    return {**fields, 'user': user['username'], 'full_name': user.get('full_name'), 'timestamp': datetime.now().isoformat()}


def flag_changes(existing: Dict[str, Any], flags: Dict[str, Any], user: Dict[str, Any]) -> List[Dict[str, Any]]:
    """History entries for the species added to or removed from each flag list being set."""
    entries = []
    for field, flag in FLAG_FIELDS.items():
        if field not in flags:
            continue
        before, after = existing.get(field) or [], flags[field] or []
        entries += [review_entry(user, species=s, flag=flag, action='added') for s in after if s not in before]
        entries += [review_entry(user, species=s, flag=flag, action='removed') for s in before if s not in after]
    return entries


def comment_entry(user: Dict[str, Any], comment_type: str, comment: str) -> Dict[str, Any]:
    return review_entry(user, type=comment_type, comment=comment)


def add_comment(update: Dict[str, Any], comments: Any, entry: Dict[str, Any], replace: bool = False) -> None:
    """Add entry to the comments in update, converting comments that are missing or in the old shape."""
    if not replace and isinstance(comments, list):
        update.setdefault('$push', {})['comments'] = entry
        return
    update.setdefault('$set', {})['comments'] = [*normalised_comments(comments), entry]


def hit_summary(sample: Dict[str, Any]) -> Optional[List[Tuple[str, Any]]]:
    """The species and abundances of a sample's results, or None without results."""
    if not has_analysis(sample):
        return None
    return sorted((species_key(hit.get('species')), relative_abundance(hit)) for hit in sample_hits(sample))


def pruned(value: Any) -> Any:
    """The value without None or empty dicts at any depth."""
    if not isinstance(value, dict):
        return value
    kept = {k: pruned(v) for k, v in value.items()}
    return {k: v for k, v in kept.items() if v is not None and v != {}}


def merged_fields(path: str, value: Any, existing: Any) -> Dict[str, Any]:
    """$set entries that add the upload's values to an existing dict, leaving out what the upload lacks."""
    value = pruned(value)
    if value is None or value == {}:
        return {}
    if not (isinstance(value, dict) and isinstance(existing, dict)):
        return {path: value}
    merged: Dict[str, Any] = {}
    for key, item in value.items():
        merged.update(merged_fields(f'{path}.{key}', item, existing.get(key)))
    return merged


def new_sample(sample_data: Dict[str, Any]) -> Dict[str, Any]:
    now = datetime.now()
    fields = {k: v for k, v in sample_data.items() if k != 'sample_id' and v is not None}
    return {**fields, 'comments': normalised_comments(fields.get('comments'), now), 'created_date': now, 'updated_date': now}


def reupload_update(sample_data: Dict[str, Any], existing: Dict[str, Any], user: Dict[str, Any], reset_review: bool = False) -> Dict[str, Any]:
    """Replace the pipeline results the upload has, keeping review work, metadata and the LIMS ID.

    Results missing from the upload are kept unless the review is reset. QC goes back to unprocessed
    when the species or abundances change, and the re-upload is noted in the QC comments.
    """
    kept = KEPT_ON_REUPLOAD - REVIEW_FIELDS if reset_review else KEPT_ON_REUPLOAD
    replaced = {
        k: v for k, v in sample_data.items()
        if k not in kept and k != 'sample_id' and (v is not None or reset_review)
    }
    if not reset_review:
        for field in MERGED_ON_REUPLOAD & replaced.keys():
            replaced.update(merged_fields(field, replaced.pop(field), existing.get(field)))
    qc_reset = (
        not reset_review and 'taxonomic_data' in replaced and existing.get('qc', 'unprocessed') != 'unprocessed'
        and hit_summary(sample_data) != hit_summary(existing)
    )
    if qc_reset:
        replaced['qc'] = 'unprocessed'

    note = ', review reset' if reset_review else ', QC reset because the species or abundances changed' if qc_reset else ''
    entry = comment_entry(user, 'qc', f'Results re-uploaded{note}')
    comments = replaced.get('comments') if reset_review else existing.get('comments')
    update: Dict[str, Any] = {'$set': {**replaced, 'updated_date': datetime.now()}}
    add_comment(update, comments, entry, replace=reset_review)
    history: Dict[str, Any] = {}
    if 'qc' in replaced:
        history['qc_history'] = review_entry(user, status=replaced['qc'] or 'unprocessed', reason='re-upload')
    flags = flag_changes(existing, replaced, user)
    if flags:
        history['species_flag_history'] = {'$each': flags}
    if history:
        update.setdefault('$push', {}).update(history)
    return update


def upsert_sample(sample_data: Dict[str, Any], user: Dict[str, Any], reset_review: bool = False) -> Tuple[str, bool, bool]:
    """Create the sample, or update it from a re-upload in one write, starting over if the sample was changed since it
    was read. Returns (id, was_created, qc_reset)."""
    sample_id = sample_data['sample_id']
    with get_db_connection() as db:
        existing = db.samples.find_one({'sample_id': sample_id})
        if existing is None:
            result = db.samples.update_one({'sample_id': sample_id}, {'$setOnInsert': new_sample(sample_data)}, upsert=True)
            if result.upserted_id is not None:
                return str(result.upserted_id), True, False
            existing = db.samples.find_one({'sample_id': sample_id})

        while True:
            update = reupload_update(sample_data, existing, user, reset_review)
            unchanged = {'_id': existing['_id'], 'updated_date': existing.get('updated_date')}
            if db.samples.update_one(unchanged, update).matched_count:
                return str(existing['_id']), False, 'qc' in update['$set'] and not reset_review
            existing = db.samples.find_one({'_id': existing['_id']})


def update_sample_qc(sample_id: str, qc_status: str, comment_text: Optional[str], user: Dict[str, Any]) -> bool:
    """Update sample QC status, recording who set it, and optionally append a QC comment."""
    update_op: Dict[str, Any] = {
        '$set': {'qc': qc_status, 'updated_date': datetime.now()},
        '$push': {'qc_history': review_entry(user, status=qc_status)},
    }
    if comment_text:
        update_op['$push']['comments'] = comment_entry(user, 'qc', comment_text)
    with get_db_connection() as db:
        result = db.samples.update_one({'sample_id': sample_id}, update_op)
    return result.matched_count > 0


def update_sample_category(sample_id: str, category: str) -> bool:
    """Set the sample's metadata category."""
    with get_db_connection() as db:
        metadata = {'$cond': [{'$eq': [{'$type': '$metadata'}, 'object']}, '$metadata', {}]}
        result = db.samples.update_one(
            {'sample_id': sample_id},
            [{'$set': {'metadata': {'$mergeObjects': [metadata, {'category': category}]}, 'updated_date': datetime.now()}}]
        )
        return result.matched_count > 0


def add_sample_comments(sample_id: str, entries: List[Dict[str, Any]]) -> bool:
    """Append comment entries to the sample."""
    update_op: Dict[str, Any] = {'$set': {'updated_date': datetime.now()}}
    if entries:
        update_op['$push'] = {'comments': {'$each': entries}}
    with get_db_connection() as db:
        result = db.samples.update_one({'sample_id': sample_id}, update_op)
    return result.matched_count > 0


def migrate_comments(db) -> int:
    """Convert samples whose comments are still in the old shape, or missing, to a list. Returns how many changed."""
    cursor = db.samples.find({'comments': {'$not': {'$type': 'array'}}}, {'comments': 1, 'updated_date': 1})
    updates = [
        UpdateOne({'_id': doc['_id'], 'comments': doc.get('comments')}, {'$set': {'comments': normalised_comments(doc.get('comments'), doc.get('updated_date'))}})
        for doc in cursor
    ]
    if updates:
        db.samples.bulk_write(updates, ordered=False)
    return len(updates)


def change_species_flags(sample_id: str, user: Dict[str, Any], change: Callable[[Dict[str, Any]], Optional[Dict[str, Any]]]) -> bool:
    """Set the flag lists that change returns for the sample's current ones, recording who added or removed each flag.

    Starts over if someone else changed the flags in between, so no flag is lost. Returns False if there is no such
    sample, or change returns None to leave it as it is.
    """
    with get_db_connection() as db:
        while True:
            existing = db.samples.find_one({'sample_id': sample_id}, {field: 1 for field in FLAG_FIELDS})
            flags = change(existing) if existing else None
            if flags is None:
                return False
            update_op: Dict[str, Any] = {'$set': {**flags, 'updated_date': datetime.now()}}
            changes = flag_changes(existing, flags, user)
            if changes:
                update_op['$push'] = {'species_flag_history': {'$each': changes}}
            unchanged = {'_id': existing['_id'], **{field: existing.get(field) for field in FLAG_FIELDS}}
            if db.samples.update_one(unchanged, update_op).matched_count:
                return True


def update_sample_species_flags(
    sample_id: str,
    user: Dict[str, Any],
    flagged_contaminants: Optional[List] = None,
    flagged_top_hits: Optional[List] = None
) -> bool:
    """Replace the sample's species flags (contaminants and/or top hits)."""
    given = {'flagged_contaminants': flagged_contaminants, 'flagged_top_hits': flagged_top_hits}
    flags = {field: species for field, species in given.items() if species is not None}
    return change_species_flags(sample_id, user, lambda existing: flags)


def flag_contaminant(sample_id: str, species: str, user: Dict[str, Any]) -> bool:
    """Add a species to the sample's contaminants. Returns whether it was added, False if it already was one."""
    def add(existing):
        contaminants = existing.get('flagged_contaminants') or []
        return None if species in contaminants else {'flagged_contaminants': [*contaminants, species]}
    return change_species_flags(sample_id, user, add)


def mark_sample_species(sample_id: str, species: Iterable[str], flag: Optional[str], user: Dict[str, Any]) -> bool:
    """Move the species to the flag list for flag, 'top_hit' or 'contaminant', or off both lists if it is None."""
    def mark(existing):
        return {field: [s for s in existing.get(field) or [] if s not in species] + (sorted(species) if name == flag else [])
                for field, name in FLAG_FIELDS.items()}
    return change_species_flags(sample_id, user, mark)


def find_negative_controls_by_run_id(sequencing_run_id: str, classification: Optional[str] = None) -> List[Dict[str, Any]]:
    """Find negative control samples by sequencing_run_id, of the same classification type when given."""
    query = {'sequencing_run_id': sequencing_run_id, 'metadata.sample_type': 'negative control'}
    if classification:
        query['classification'] = {'$in': [classification, None]}
    with get_db_connection() as db:
        cursor = db.samples.find(
            query,
            {
                'sample_id': 1,
                'sample_name': 1,
                'taxonomic_data.hits': 1,
                '_id': 0
            }
        )
        return cursor.to_list(length=None)


def get_contamination_analysis(sequencing_run_id: str) -> Dict[str, Any]:
    """Analyze contamination/barcode hopping for a sequencing run.

    Finds species present in negative controls and analyzes their abundance
    distribution across normal samples in the same sequencing run.
    """
    with get_db_connection() as db:
        # Get negative control samples
        negative_controls = find_negative_controls_by_run_id(sequencing_run_id)

        if not negative_controls:
            return {
                'contaminating_species': [],
                'normal_samples_count': 0,
                'sequencing_run_id': sequencing_run_id,
                'message': 'No negative control samples found for this sequencing run'
            }

        # Extract unique species from negative controls, tracking which controls they came from
        species_to_negative_controls = {}  # species -> list of negative control sample_names
        neg_control_species_abundances = {}  # species -> {sample_name -> abundance}
        neg_control_species_counts = {}  # species -> {sample_name -> estimated_counts}
        for negative_sample in negative_controls:
            sample_name = negative_sample.get('sample_name') or negative_sample.get('sample_id', 'Unknown')
            for hit in sample_hits(negative_sample):
                species = hit.get('species')
                if species and species.strip():
                    species = species.strip()
                    if species not in species_to_negative_controls:
                        species_to_negative_controls[species] = []
                    if sample_name not in species_to_negative_controls[species]:
                        species_to_negative_controls[species].append(sample_name)
                    if species not in neg_control_species_abundances:
                        neg_control_species_abundances[species] = {}
                    neg_control_species_abundances[species][sample_name] = (hit.get('abundance') or 0)
                    if species not in neg_control_species_counts:
                        neg_control_species_counts[species] = {}
                    neg_control_species_counts[species][sample_name] = hit.get('estimated_counts')

        contaminating_species = set(species_to_negative_controls.keys())

        if not contaminating_species:
            return {
                'contaminating_species': [],
                'normal_samples_count': 0,
                'sequencing_run_id': sequencing_run_id,
                'message': 'No species detected in negative control samples'
            }

        # Get normal samples (exclude negative controls) from the same sequencing run
        normal_samples_cursor = db.samples.find(
            {
                'sequencing_run_id': sequencing_run_id,
                'metadata.sample_type': {'$ne': 'negative control'}
            },
            {
                'sample_id': 1,
                'sample_name': 1,
                'taxonomic_data.hits': 1,
                '_id': 0
            }
        )
        normal_samples = normal_samples_cursor.to_list(length=None)

        if not normal_samples:
            return {
                'contaminating_species': list(contaminating_species),
                'normal_samples_count': 0,
                'sequencing_run_id': sequencing_run_id,
                'message': 'No normal samples found for abundance analysis'
            }

        # Analyze abundance of contaminating species in normal samples
        species_analysis = {}
        for species in contaminating_species:
            abundances = []
            detected_samples = []
            estimated_counts_list = []

            for sample in normal_samples:
                # Find this species in the sample's hits
                for hit in sample_hits(sample):
                    hit_species = (hit.get('species') or '').strip()
                    if hit_species == species:
                        abundance = (hit.get('abundance') or 0)
                        abundances.append(abundance)
                        detected_samples.append(sample.get('sample_name') or sample.get('sample_id'))
                        estimated_counts_list.append(hit.get('estimated_counts'))
                        break

            # Calculate average abundance for sorting
            avg_abundance = sum(abundances) / len(abundances) if abundances else 0

            species_analysis[species] = {
                'abundances': abundances,
                'estimated_counts': estimated_counts_list,
                'detected_in_samples': detected_samples,
                'detection_rate': len(abundances) / len(normal_samples) * 100 if normal_samples else 0,
                'average_abundance': avg_abundance,
                'source_negative_controls': species_to_negative_controls.get(species, [])
            }

        # Sort species by average abundance (highest first)
        sorted_species_items = sorted(species_analysis.items(), 
                                    key=lambda x: x[1]['average_abundance'], 
                                    reverse=True)
        species_analysis = dict(sorted_species_items)

        # Build plot_data for stacked bar chart:
        # clinical samples first (sorted), then negative controls (sorted)
        plot_samples = (
            [{'sample_name': s.get('sample_name') or s.get('sample_id'), 'type': 'clinical'}
             for s in sorted(normal_samples, key=lambda x: x.get('sample_name') or x.get('sample_id', ''))]
            + [{'sample_name': s.get('sample_name') or s.get('sample_id'), 'type': 'negative_control'}
               for s in sorted(negative_controls, key=lambda x: x.get('sample_name') or x.get('sample_id', ''))]
        )

        plot_species_abundances = {}
        plot_species_estimated_counts = {}
        for species in list(species_analysis.keys()):
            clinical_abund_map = dict(zip(
                species_analysis[species]['detected_in_samples'],
                species_analysis[species]['abundances']
            ))
            clinical_counts_map = dict(zip(
                species_analysis[species]['detected_in_samples'],
                species_analysis[species]['estimated_counts']
            ))
            nc_abund_map = neg_control_species_abundances.get(species, {})
            nc_counts_map = neg_control_species_counts.get(species, {})
            plot_species_abundances[species] = [
                clinical_abund_map.get(s['sample_name'], 0.0) if s['type'] == 'clinical'
                else nc_abund_map.get(s['sample_name'], 0.0)
                for s in plot_samples
            ]
            plot_species_estimated_counts[species] = [
                clinical_counts_map.get(s['sample_name']) if s['type'] == 'clinical'
                else nc_counts_map.get(s['sample_name'])
                for s in plot_samples
            ]

        return {
            'contaminating_species': list(contaminating_species),
            'normal_samples_count': len(normal_samples),
            'species_analysis': species_analysis,
            'negative_controls_count': len(negative_controls),
            'sequencing_run_id': sequencing_run_id,
            'message': None if contaminating_species else 'No contamination detected',
            'plot_data': {
                'samples': plot_samples,
                'species_abundances': plot_species_abundances,
                'species_estimated_counts': plot_species_estimated_counts,
                'n_clinical': len(normal_samples),
            }
        }


def get_qc_overview_analysis(sequencing_run_id: str) -> Dict[str, Any]:
    """Get QC overview analysis including Sanger species matching."""
    with get_db_connection() as db:
        # Get all samples for this sequencing run
        samples_cursor = db.samples.find(
            {'sequencing_run_id': sequencing_run_id},
            {
                'sample_id': 1,
                'metadata': 1,
                'taxonomic_data.hits': 1,
                'qc': 1,
                'classification': 1,
                '_id': 0
            }
        )
        all_samples = samples_cursor.to_list(length=None)

        if not all_samples:
            return {'message': 'No samples found for this sequencing run'}

        # Analyze Sanger expected species matching
        sanger_analysis = {'species_matches': 0, 'genus_matches': 0, 'total_analyzed': 0}
        sample_type_counts = {'clinical': 0, 'negative control': 0, 'positive control': 0}
        material_type_counts = {}
        qc_status_counts = {'passed': 0, 'failed': 0, 'unprocessed': 0}
        classification_counts = {}

        for sample in all_samples:
            metadata = sample.get('metadata') or {}
            sample_type = metadata.get('sample_type')
            multiple_finds = metadata.get('multiple_finds')
            sanger_expected = metadata.get('sanger_expected_species')
            material_type = metadata.get('material')

            # Count sample types
            if sample_type:
                sample_type_counts[sample_type] = sample_type_counts.get(sample_type, 0) + 1

            # Count material types
            if material_type:
                material_type_counts[material_type] = material_type_counts.get(material_type, 0) + 1

            # Count QC statuses
            qc = sample.get('qc', 'unprocessed')
            qc_status_counts[qc] = qc_status_counts.get(qc, 0) + 1

            # Count classification types
            classification = sample.get('classification') or 'Unknown'
            classification_counts[classification] = classification_counts.get(classification, 0) + 1

            # Analyze Sanger matching only if multiple_finds is False and sanger_expected exists
            if multiple_finds is False and sanger_expected:
                sanger_analysis['total_analyzed'] += 1
                taxonomic_hits = sample_hits(sample)

                if taxonomic_hits:
                    # Get top hit (highest abundance)
                    top_hit = max(taxonomic_hits, key=lambda x: x.get('abundance') or 0)
                    detected_species = (top_hit.get('species') or '').strip().lower()
                    detected_genus = (top_hit.get('genus') or '').strip().lower()

                    # Check species-level match
                    if detected_species and detected_species == sanger_expected.strip().lower():
                        sanger_analysis['species_matches'] += 1
                        sanger_analysis['genus_matches'] += 1  # Species match implies genus match
                    # Check genus-level match
                    elif detected_genus and sanger_expected.strip().lower().startswith(detected_genus):
                        sanger_analysis['genus_matches'] += 1

        return {
            'total_samples': len(all_samples),
            'sample_type_counts': sample_type_counts,
            'material_type_counts': material_type_counts,
            'qc_status_counts': qc_status_counts,
            'classification_counts': classification_counts,
            'sanger_analysis': sanger_analysis,
            'sequencing_run_id': sequencing_run_id
        }


def get_read_quality_analysis(sequencing_run_id: str) -> Dict[str, Any]:
    """Get read quality analysis across all samples in sequencing run."""
    with get_db_connection() as db:
        samples_cursor = db.samples.find(
            {'sequencing_run_id': sequencing_run_id},
            {
                'sample_id': 1,
                'nanoplot': 1,
                '_id': 0
            }
        )
        samples = samples_cursor.to_list(length=None)

        if not samples:
            return {'message': 'No samples found for this sequencing run'}

        quality_data = []
        # Aggregate metrics for box plots
        metrics = {
            'processed_reads': {'processed': [], 'unprocessed': []},
            'mean_quality': {'processed': [], 'unprocessed': []},
            'mean_length': {'processed': [], 'unprocessed': []},
            'total_bases': {'processed': [], 'unprocessed': []}
        }
        sample_ids = {'processed': [], 'unprocessed': []}

        for sample in samples:
            sample_id = sample.get('sample_id')
            nanoplot = sample.get('nanoplot') or {}
            processed_stats = (nanoplot.get('processed') or {}).get('nanostats') or {}
            unprocessed_stats = (nanoplot.get('unprocessed') or {}).get('nanostats') or {}

            # Include sample if it has any nanoplot data (even if nanostats are empty)
            if nanoplot and (nanoplot.get('processed') or nanoplot.get('unprocessed')):
                quality_data.append({
                    'sample_id': sample_id,
                    'processed': processed_stats,
                    'unprocessed': unprocessed_stats
                })

                # Collect processed metrics for box plots
                if processed_stats:
                    if processed_stats.get('number_of_reads'):
                        metrics['processed_reads']['processed'].append(processed_stats.get('number_of_reads'))
                        sample_ids['processed'].append(sample_id)
                    if processed_stats.get('mean_read_quality'):
                        metrics['mean_quality']['processed'].append(processed_stats.get('mean_read_quality'))
                    if processed_stats.get('mean_read_length'):
                        metrics['mean_length']['processed'].append(processed_stats.get('mean_read_length'))
                    if processed_stats.get('total_bases'):
                        metrics['total_bases']['processed'].append(processed_stats.get('total_bases'))

                # Collect unprocessed metrics for box plots
                if unprocessed_stats:
                    if unprocessed_stats.get('number_of_reads'):
                        metrics['processed_reads']['unprocessed'].append(unprocessed_stats.get('number_of_reads'))
                        sample_ids['unprocessed'].append(sample_id)
                    if unprocessed_stats.get('mean_read_quality'):
                        metrics['mean_quality']['unprocessed'].append(unprocessed_stats.get('mean_read_quality'))
                    if unprocessed_stats.get('mean_read_length'):
                        metrics['mean_length']['unprocessed'].append(unprocessed_stats.get('mean_read_length'))
                    if unprocessed_stats.get('total_bases'):
                        metrics['total_bases']['unprocessed'].append(unprocessed_stats.get('total_bases'))

        return {
            'sequencing_run_id': sequencing_run_id,
            'samples_analyzed': len(quality_data),
            'total_reads': sum(metrics['processed_reads']['processed']) + sum(metrics['processed_reads']['unprocessed']),
            'quality_data': quality_data,
            'metrics': metrics,
            'sample_ids': sample_ids
        }


def get_taxonomic_diversity_analysis(sequencing_run_id: str) -> Dict[str, Any]:
    """Get taxonomic diversity analysis for sequencing run."""
    with get_db_connection() as db:
        samples_cursor = db.samples.find(
            {'sequencing_run_id': sequencing_run_id},
            {
                'sample_id': 1,
                'taxonomic_data.hits': 1,
                'metadata.sample_type': 1,
                '_id': 0
            }
        )
        samples = samples_cursor.to_list(length=None)

        if not samples:
            return {'message': 'No samples found for this sequencing run'}

        coverage_data = []
        for sample in samples:
            sample_id = sample.get('sample_id')
            sample_type = (sample.get('metadata') or {}).get('sample_type')
            hits = sample_hits(sample)

            if hits:
                # Calculate Shannon diversity index
                total_abundance = sum((hit.get('abundance') or 0) for hit in hits)
                shannon_diversity = 0
                if total_abundance > 0:
                    for hit in hits:
                        abundance = (hit.get('abundance') or 0)
                        if abundance > 0:
                            proportion = abundance / total_abundance
                            shannon_diversity -= proportion * math.log(proportion)

                coverage_data.append({
                    'sample_id': sample_id,
                    'sample_type': sample_type,
                    'total_species': len(hits),
                    'shannon_diversity': shannon_diversity,
                    'top_species_abundance': max((hit.get('abundance') or 0) for hit in hits) if hits else 0
                })

        return {
            'sequencing_run_id': sequencing_run_id,
            'samples_analyzed': len(coverage_data),
            'diversity_data': coverage_data
        }


def get_positive_control_validation(sequencing_run_id: str) -> Dict[str, Any]:
    """Get positive control validation analysis."""
    with get_db_connection() as db:
        # Find positive control samples
        positive_controls_cursor = db.samples.find(
            {
                'sequencing_run_id': sequencing_run_id,
                'metadata.sample_type': 'positive control'
            },
            {
                'sample_id': 1,
                'taxonomic_data.hits': 1,
                'metadata': 1,
                '_id': 0
            }
        )
        positive_controls = positive_controls_cursor.to_list(length=None)

        if not positive_controls:
            return {'message': 'No positive control samples found for this sequencing run'}

        validation_results = []
        for control in positive_controls:
            sample_id = control.get('sample_id')
            metadata = control.get('metadata') or {}
            hits = sample_hits(control)

            # Check if expected species are detected
            expected_species = metadata.get('sanger_expected_species')
            spike_species = metadata.get('spike_concentration')

            top_species = None
            expected_detected = False
            if hits:
                top_hit = max(hits, key=lambda x: x.get('abundance') or 0)
                top_species = top_hit.get('species')

                if expected_species:
                    expected_detected = any(
                        (hit.get('species') or '').lower() == expected_species.lower()
                        for hit in hits
                    )

            validation_results.append({
                'sample_id': sample_id,
                'expected_species': expected_species,
                'spike_concentration': spike_species,
                'top_detected_species': top_species,
                'expected_species_detected': expected_detected,
                'total_species_detected': len(hits)
            })

        return {
            'sequencing_run_id': sequencing_run_id,
            'positive_controls_count': len(positive_controls),
            'validation_results': validation_results
        }
