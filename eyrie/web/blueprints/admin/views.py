from flask import Blueprint, render_template, redirect, url_for, request, flash
from ...auth import jwt_required, admin_required, get_current_user
from ... import data as eyrie_data
from ...data import ApiError, create_admin_user, delete_admin_user, get_admin_users, get_spike_settings, update_admin_user

bp = Blueprint('admin', __name__, url_prefix='', template_folder='templates')

ROLES = ['user', 'uploader', 'admin']

@bp.route("/admin")
@jwt_required
@admin_required
def dashboard():
    return redirect(url_for('admin.users'))

@bp.route("/admin/users")
@jwt_required
@admin_required
def users():
    """User management page"""
    try:
        users_data = get_admin_users()
    except ApiError as error:
        flash(f'Failed to load users: {error.detail}', 'error')
        users_data = []
    return render_template('users.html', users=users_data, current_user=get_current_user())

@bp.route("/admin/users/new", methods=['GET', 'POST'])
@jwt_required
@admin_required
def create_user():
    """Create new user"""
    if request.method == 'GET':
        return render_template('create_user.html', current_user=get_current_user())

    data = {
        'username': request.form.get('username'),
        'email': request.form.get('email'),
        'full_name': request.form.get('full_name', ''),
        'password': request.form.get('password'),
        'role': request.form.get('role', 'user')
    }

    if not all([data['username'], data['email'], data['password']]):
        flash('Please fill in all required fields.', 'error')
        return render_template('create_user.html', current_user=get_current_user(), form_data=data)

    try:
        create_admin_user(data)
    except ApiError as error:
        flash(f'Failed to create user: {error_message(error)}', 'error')
        return render_template('create_user.html', current_user=get_current_user(), form_data=data)
    flash(f'User {data["username"]} created successfully.', 'success')
    return redirect(url_for('admin.users'))

@bp.route("/admin/users/<user_id>/edit", methods=['GET', 'POST'])
@jwt_required
@admin_required
def edit_user(user_id):
    """Edit existing user"""
    if request.method == 'GET':
        try:
            user = next((u for u in get_admin_users() if u['_id'] == user_id), None)
        except ApiError:
            flash('Failed to load user data.', 'error')
            return redirect(url_for('admin.users'))
        if not user:
            flash('User not found.', 'error')
            return redirect(url_for('admin.users'))
        return render_template('edit_user.html', user=user, current_user=get_current_user())

    data = {
        'email': request.form.get('email'),
        'full_name': request.form.get('full_name', ''),
        'role': request.form.get('role'),
        'is_active': 'is_active' in request.form
    }

    password = request.form.get('password')
    if password:
        data['password'] = password

    try:
        update_admin_user(user_id, data)
    except ApiError as error:
        flash(f'Failed to update user: {error_message(error)}', 'error')
        return redirect(url_for('admin.edit_user', user_id=user_id))
    flash('User updated successfully.', 'success')
    return redirect(url_for('admin.users'))


def error_message(error):
    """The API error's detail, or the fields that failed validation"""
    if isinstance(error.detail, list):
        return '; '.join(f"{item['loc'][-1]}: {item['msg']}" for item in error.detail)
    return error.detail

def selected_user_ids():
    """Selected users, leaving out the signed-in admin so they cannot lock themselves out."""
    current_user = get_current_user()
    own_id = current_user.user_id if current_user else None
    selected = request.form.getlist('user_ids')
    skipped_self = own_id in selected
    return [user_id for user_id in selected if user_id != own_id], skipped_self


def apply_to_selected_users(action, past_tense):
    user_ids, skipped_self = selected_user_ids()
    if not user_ids:
        flash('No other users selected.' if skipped_self else 'No users selected.', 'warning')
        return redirect(url_for('admin.users'))
    failed = 0
    for user_id in user_ids:
        try:
            action(user_id)
        except Exception:
            failed += 1
    done = len(user_ids) - failed
    flash(f"{past_tense} {done} user{'' if done == 1 else 's'}."
          + (' Your own account was skipped.' if skipped_self else '')
          + (f' {failed} failed.' if failed else ''), 'warning' if failed else 'success')
    return redirect(url_for('admin.users'))


@bp.route("/admin/users/update", methods=['POST'])
@jwt_required
@admin_required
def update_users():
    """Update the role and/or status of the selected users"""
    data = {}
    role = request.form.get('role')
    if role in ROLES:
        data['role'] = role
    status = request.form.get('status')
    if status in ('active', 'inactive'):
        data['is_active'] = status == 'active'
    if not data:
        flash('Nothing to update: choose a role or status.', 'warning')
        return redirect(url_for('admin.users'))
    return apply_to_selected_users(lambda user_id: update_admin_user(user_id, data), 'Updated')


@bp.route("/admin/users/activate", methods=['POST'])
@jwt_required
@admin_required
def activate_users():
    """Activate the selected users"""
    return apply_to_selected_users(lambda user_id: update_admin_user(user_id, {'is_active': True}), 'Activated')


@bp.route("/admin/users/deactivate", methods=['POST'])
@jwt_required
@admin_required
def deactivate_users():
    """Deactivate the selected users"""
    return apply_to_selected_users(lambda user_id: update_admin_user(user_id, {'is_active': False}), 'Deactivated')


@bp.route("/admin/users/delete", methods=['POST'])
@jwt_required
@admin_required
def delete_users():
    """Delete the selected users"""
    return apply_to_selected_users(delete_admin_user, 'Deleted')


def spike_settings_saved(change, action):
    """Whether change() worked, with an error message if not"""
    try:
        change()
        return True
    except ApiError as error:
        flash(f'Failed to {action}: {error_message(error)}', 'error')
        return False


@bp.route("/admin/settings/spike-species")
@jwt_required
@admin_required
def spike_species():
    settings = {'species': [], 'normaliser': None}
    try:
        settings = get_spike_settings()
    except ApiError as error:
        flash(f'Failed to load spike species: {error.detail}', 'error')
    return render_template('spike_species.html', settings=settings, current_user=get_current_user())


@bp.route("/admin/settings/spike-species/add", methods=['POST'])
@jwt_required
@admin_required
def add_spike_species():
    species = request.form.get('species', '').strip()
    if not species:
        flash('Enter a species name.', 'warning')
        return redirect(url_for('admin.spike_species'))
    added = []
    if spike_settings_saved(lambda: added.append(eyrie_data.add_spike_species(species)), f'add {species}'):
        if added[0]:
            flash(f'Added {species}.', 'success')
        else:
            flash(f'{species} is already a spike species.', 'warning')
    return redirect(url_for('admin.spike_species'))


@bp.route("/admin/settings/spike-species/remove", methods=['POST'])
@jwt_required
@admin_required
def remove_spike_species():
    species = request.form.getlist('species')
    if not species:
        flash('No species selected.', 'warning')
        return redirect(url_for('admin.spike_species'))
    if spike_settings_saved(lambda: eyrie_data.remove_spike_species(species), 'remove spike species'):
        flash(f"Removed {', '.join(species)}.", 'success')
    return redirect(url_for('admin.spike_species'))


def save_spike_normaliser(normaliser, message):
    if spike_settings_saved(lambda: eyrie_data.set_spike_normaliser(normaliser), 'update the normalising species'):
        flash(message, 'success')
    return redirect(url_for('admin.spike_species'))


@bp.route("/admin/settings/spike-species/normaliser", methods=['POST'])
@jwt_required
@admin_required
def set_spike_normaliser():
    species = request.form.getlist('species')
    if len(species) != 1:
        flash('Select exactly one species to use as the normaliser.', 'warning')
        return redirect(url_for('admin.spike_species'))
    return save_spike_normaliser(species[0], f'{species[0]} is now the normalising species.')


@bp.route("/admin/settings/spike-species/normaliser/clear", methods=['POST'])
@jwt_required
@admin_required
def clear_spike_normaliser():
    return save_spike_normaliser(None, 'Cleared the normalising species.')


@bp.route("/admin/settings/spike-species/thresholds", methods=['POST'])
@jwt_required
@admin_required
def set_classification_thresholds():
    try:
        thresholds = {
            'enrichment_fold': float(request.form.get('enrichment_fold', '')),
            'low_abundance_cutoff': round(float(request.form.get('low_abundance_percent', '')) / 100, 8),
        }
        if not (1 <= thresholds['enrichment_fold'] <= 10000 and 0 <= thresholds['low_abundance_cutoff'] <= 1):
            raise ValueError
    except ValueError:
        flash('Enter an enrichment fold from 1 to 10000 and a low abundance cutoff from 0 to 100%.', 'warning')
        return redirect(url_for('admin.spike_species'))
    if spike_settings_saved(lambda: eyrie_data.set_classification_thresholds(thresholds), 'update the thresholds'):
        flash('Updated the thresholds for new sequencing runs.', 'success')
    return redirect(url_for('admin.spike_species'))
