from urllib.parse import urlencode

import requests

from flask import Blueprint, abort, flash, redirect, render_template, jsonify, request, url_for
from werkzeug.exceptions import HTTPException
from ...auth import jwt_required, get_current_user
from ...eyrie import (
    get_current_user_from_backend,
    get_sample_from_backend, get_negative_controls_from_backend, get_classification_from_backend,
    update_sample_qc, update_sample_comment,
    update_sample_species_flags, serve_analysis_file, get_analysis_path
)
from ...utils.links import local_path

bp = Blueprint('sample', __name__, url_prefix='', template_folder='templates')

QC_STATUSES = ('passed', 'failed', 'unprocessed')
COMMENT_TYPES = {'qc': 'QC comment', 'general': 'General comment'}
FLAG_ACTIONS = {'top_hit': 'Marked {} as top hits', 'contaminant': 'Marked {} as contaminants', 'clear': 'Cleared flags on {}'}

@bp.route("/sample/<sample_id>")
@jwt_required
def sample_overview(sample_id):
    try:
        # Get return_to parameter if provided
        return_to = local_path(request.args.get('return_to'))

        # Get sample data for server-side rendering
        sample = get_sample_from_backend(sample_id)
        analysis_base_path = get_analysis_path(sample)
        return render_template('sample_overview.html', sample_id=sample_id, sample=sample, current_user=get_current_user(), analysis_base_path=analysis_base_path, return_to=return_to)
    except HTTPException:
        raise  # Let Flask handle HTTP errors (401, 403, etc.)
    except Exception as e:
        # If sample data can't be loaded, still render the template but with empty sample
        print(f"Error loading sample data for overview: {e}")
        print(f"Error type: {type(e).__name__}")
        import traceback
        print(f"Traceback: {traceback.format_exc()}")
        return_to = local_path(request.args.get('return_to'))
        return render_template('sample_overview.html', sample_id=sample_id, sample=None, current_user=get_current_user(), return_to=return_to)

@bp.route("/sample/<sample_id>/classification")
@jwt_required
def sample_classification(sample_id):
    try:
        # Get return_to parameter if provided
        return_to = local_path(request.args.get('return_to'))

        # Get sample data for server-side rendering
        sample = get_sample_from_backend(sample_id)
        analysis_base_path = get_analysis_path(sample)

        # Get negative controls from the same sequencing run
        negative_controls = []
        try:
            negative_controls = get_negative_controls_from_backend(sample_id)
        except Exception as neg_error:
            print(f"Warning: Could not load negative controls: {neg_error}")

        try:
            classification = get_classification_from_backend(sample_id)
            if sample.get('taxonomic_data'):
                sample['taxonomic_data']['hits'] = classification['hits']
            sample['spike'] = classification['spike']
            sample['classification_thresholds'] = classification['thresholds']
            sample['classification_settings'] = classification['spike_settings']
            sample['excluded_controls'] = classification.get('excluded_controls', [])
            sample['configured_normaliser'] = classification['spike_settings']['normaliser']
            sample['normaliser_missing'] = bool(sample['configured_normaliser']) and not classification['normaliser']
            sample['no_normaliser_set'] = bool(classification['negative_controls']) and not sample['configured_normaliser']
            sample['controls_without_normaliser'] = classification.get('controls_without_normaliser', [])
        except Exception as classification_error:
            print(f"Warning: Could not load classification: {classification_error}")
            sample['classification_unavailable'] = True

        return render_template('sample_classification.html', sample_id=sample_id, sample=sample, negative_controls=negative_controls, current_user=get_current_user(), analysis_base_path=analysis_base_path, return_to=return_to)
    except HTTPException:
        raise  # Let Flask handle HTTP errors (401, 403, etc.)
    except Exception as e:
        # If sample data can't be loaded, still render the template but with empty sample
        print(f"Error loading sample data for classification view: {e}")
        return_to = local_path(request.args.get('return_to'))
        return render_template('sample_classification.html', sample_id=sample_id, sample=None, negative_controls=[], current_user=get_current_user(), return_to=return_to)

@bp.route("/sample/<sample_id>/species-flags", methods=['POST'])
@jwt_required
def flag_species(sample_id):
    """Mark the selected species as top hits or contaminants, or clear their flags"""
    action = request.form.get('action')
    if action not in FLAG_ACTIONS:
        abort(400)
    species = set(request.form.getlist('species'))
    if species:
        sample = get_sample_from_backend(sample_id)
        top_hits = [s for s in sample.get('flagged_top_hits') or [] if s not in species]
        contaminants = [s for s in sample.get('flagged_contaminants') or [] if s not in species]
        if action == 'top_hit':
            top_hits += sorted(species)
        elif action == 'contaminant':
            contaminants += sorted(species)
        update_sample_species_flags(sample_id, {'flagged_top_hits': top_hits, 'flagged_contaminants': contaminants})
        message = FLAG_ACTIONS[action].format(f"{len(species)} species")
    else:
        message = 'No species selected'
    back = url_for('sample.sample_classification', sample_id=sample_id)
    return redirect(f"{back}?{urlencode({'message': message})}")


def back_to_overview(sample_id):
    return_to = local_path(request.form.get('return_to'))
    return redirect(url_for('sample.sample_overview', sample_id=sample_id, return_to=return_to))


@bp.route("/sample/<sample_id>/qc", methods=['POST'])
@jwt_required
def set_qc(sample_id):
    """Set the sample's QC status, with a comment that failing requires"""
    status = request.form.get('status')
    if status not in QC_STATUSES:
        abort(400)
    comment = request.form.get('comment', '').strip() or None
    if status == 'failed' and not comment:
        flash('Give a reason when failing QC', 'error')
    else:
        try:
            update_sample_qc(sample_id, {'qc': status, 'comment': comment})
            flash(f'QC set to {status}', 'success')
        except requests.RequestException as error:
            flash(f'Failed to set QC: {error}', 'error')
    return back_to_overview(sample_id)


@bp.route("/sample/<sample_id>/comments", methods=['POST'])
@jwt_required
def add_comment(sample_id):
    """Add a QC or general comment to the sample"""
    kind = request.form.get('type')
    if kind not in COMMENT_TYPES:
        abort(400)
    comment = request.form.get('comment', '').strip()
    if comment:
        try:
            update_sample_comment(sample_id, {'type': kind, 'comment': comment})
            flash(f'{COMMENT_TYPES[kind]} added', 'success')
        except requests.RequestException as error:
            flash(f'Failed to add the comment: {error}', 'error')
    else:
        flash('Write a comment first', 'error')
    return back_to_overview(sample_id)


@bp.route("/sample/<sample_id>/nanoplot")
@jwt_required
def sample_nanoplot(sample_id):
    try:
        # Get return_to parameter if provided
        return_to = local_path(request.args.get('return_to'))

        # Get sample data for server-side rendering
        sample = get_sample_from_backend(sample_id)
        analysis_base_path = get_analysis_path(sample)
        return render_template('sample_nanoplot.html', sample_id=sample_id, sample=sample, current_user=get_current_user(), analysis_base_path=analysis_base_path, return_to=return_to)
    except HTTPException:
        raise  # Let Flask handle HTTP errors (401, 403, etc.)
    except Exception as e:
        # If sample data can't be loaded, still render the template but with empty sample
        print(f"Error loading sample data for nanoplot: {e}")
        return_to = local_path(request.args.get('return_to'))
        return render_template('sample_nanoplot.html', sample_id=sample_id, sample=None, current_user=get_current_user(), return_to=return_to)

# API Routes
@bp.route("/api/sample/<sample_id>")
@jwt_required
def get_sample_api(sample_id):
    """Get sample data from backend API"""
    try:
        data = get_sample_from_backend(sample_id)
        return jsonify(data)
    except ValueError as e:
        return jsonify({'error': 'Backend authentication required'}), 401
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@bp.route("/api/sample/<sample_id>/qc", methods=['PUT'])
@jwt_required
def update_qc_api(sample_id):
    """Update sample QC status"""
    try:
        from flask import request
        data = request.get_json()
        result = update_sample_qc(sample_id, data)
        return jsonify(result)
    except ValueError as e:
        return jsonify({'error': 'Backend authentication required'}), 401
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@bp.route("/api/sample/<sample_id>/comment", methods=['PUT'])
@jwt_required
def update_comment_api(sample_id):
    """Update sample comment"""
    try:
        from flask import request
        data = request.get_json()
        result = update_sample_comment(sample_id, data)
        return jsonify(result)
    except ValueError as e:
        return jsonify({'error': 'Backend authentication required'}), 401
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@bp.route("/api/sample/<sample_id>/species-flags", methods=['PUT'])
@jwt_required
def update_species_flags_api(sample_id):
    """Update sample species flags"""
    try:
        from flask import request
        data = request.get_json()
        result = update_sample_species_flags(sample_id, data)
        return jsonify(result)
    except ValueError as e:
        return jsonify({'error': 'Backend authentication required'}), 401
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# Analysis file serving endpoint
@bp.route("/analysis-files/<path:file_path>", methods=['GET'])
@jwt_required
def serve_data_file_endpoint(file_path):
    """Serve analysis files from /app/analysis-files directory once the backend has accepted the login"""
    get_current_user_from_backend()
    return serve_analysis_file(file_path)
