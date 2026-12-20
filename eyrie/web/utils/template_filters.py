"""
Jinja2 template filters for server-side formatting
"""
import re
from datetime import datetime

from markupsafe import Markup

from ..config import settings


def format_number_filter(num):
    """Format number with locale formatting"""
    if not num:
        return '--'
    return f"{num:,}"

def format_bases_filter(bases):
    """Format bases with appropriate unit"""
    if not bases:
        return '--'
    if bases >= 1e9:
        return f"{bases / 1e9:.1f} Gb"
    elif bases >= 1e6:
        return f"{bases / 1e6:.1f} Mb"
    elif bases >= 1e3:
        return f"{bases / 1e3:.1f} Kb"
    return f"{bases} bp"

def format_quality_filter(quality):
    """Format quality score"""
    if not quality:
        return '--'
    return f"Q{quality:.1f}"

def format_length_filter(length):
    """Format length in bp"""
    if not length:
        return '--'
    return f"{round(length):,} bp"

def qc_badge_class_filter(qc):
    """Get CSS class for QC badge"""
    qc_classes = {
        'passed': 'bg-success',
        'failed': 'bg-danger', 
        'unprocessed': 'bg-secondary'
    }
    return qc_classes.get(qc, 'bg-secondary')

def format_date_filter(date_obj):
    """Format date for display"""
    if not date_obj:
        return '--'
    if isinstance(date_obj, str):
        try:
            date_obj = datetime.fromisoformat(date_obj)
        except ValueError:
            return date_obj
    if hasattr(date_obj, 'strftime'):
        return date_obj.strftime('%Y-%m-%d %H:%M')
    return str(date_obj)

def shannon_diversity_filter(species_hits):
    """Calculate Shannon diversity index - fallback if not pre-calculated"""
    if not species_hits:
        return 0.0
    
    # Handle case where species_hits might be the wrong data type
    if not isinstance(species_hits, list):
        return '--'
        
    try:
        total = sum(sp.get('abundance', 0) for sp in species_hits)
        if total == 0:
            return 0.0
        
        diversity = 0
        for sp in species_hits:
            abundance = sp.get('abundance', 0)
            if abundance > 0:
                proportion = abundance / total
                diversity -= proportion * __import__('math').log(proportion)
        
        return round(diversity, 2)
    except Exception:
        return '--'

def dominant_species_filter(species_hits):
    """Find dominant species - fallback if not pre-calculated"""
    if not species_hits:
        return '--'

    # Handle case where species_hits might be the wrong data type
    if not isinstance(species_hits, list):
        return '--'

    try:
        dominant = max(species_hits, key=lambda sp: sp.get('abundance', 0), default=None)
        return dominant.get('species', '--') if dominant else '--'
    except Exception:
        return '--'

def library_concentration_class_filter(concentration):
    """Get the table cell colour class for a library concentration."""
    if not concentration:
        return ''
    try:
        value = float(concentration)
        if value < 1:
            return 'table-danger'
        return ''  # Normal - no special styling
    except (ValueError, TypeError):
        return ''

RUN_DATE_PATTERNS = [
    (r'(?<!\d)(\d{4})[_-]?(\d{2})[_-]?(\d{2})(?!\d)', 0),
    (r'(?<!\d)(\d{2})(\d{2})(\d{2})(?!\d)', 2000),
]


def compact_html_filter(html):
    """Remove whitespace between tags, e.g. to keep large tables small."""
    return Markup(re.sub(r'>\s+<', '><', str(html)).strip())


def seqrun_date_filter(sequencing_run_id):
    """Run date from the first YYYYMMDD, YYYY_MM_DD or YYMMDD in a sequencing run ID, e.g. 20250930_1234_MN12345_FAQ12345."""
    for pattern, century in RUN_DATE_PATTERNS:
        for year, month, day in re.findall(pattern, sequencing_run_id or ''):
            try:
                return datetime(century + int(year), int(month), int(day)).date().isoformat()
            except ValueError:
                continue
    return None


def read_stats_filter(sample):
    """Read count, percentage filtered out and mean quality after filtering."""
    nanoplot = sample.get('nanoplot') or {}
    before = (nanoplot.get('unprocessed') or {}).get('nanostats') or {}
    after = (nanoplot.get('processed') or {}).get('nanostats') or {}
    reads_before = before.get('number_of_reads')
    reads = after.get('number_of_reads')
    filtered_percent = None
    if reads_before and reads is not None:
        filtered_percent = 100 * (reads_before - reads) / reads_before
    return {'reads': reads, 'filtered_percent': filtered_percent, 'quality': after.get('mean_read_quality')}


def qc_class_filter(value, metric):
    """Get the table cell colour class for a QC statistic from the configured boundaries."""
    if value is None:
        return ''
    for operator, threshold, level in settings.qc_boundaries.get(metric, []):
        if (value < threshold) if operator == '<' else (value > threshold):
            return f'table-{level}'
    return ''


def current_flags_filter(sample, field):
    """The sample's flags in field on species still in its results."""
    species = {hit.get('species') for hit in (sample.get('taxonomic_data') or {}).get('hits') or []}
    return [flagged for flagged in sample.get(field) or [] if flagged in species]


def initials_filter(entry):
    """Initials of the full name in a review entry, e.g. Ryan James Kennedy -> RJK, or the username without one."""
    if not entry:
        return '-'
    full_name = (entry.get('full_name') or '').strip()
    return ''.join(part[0].upper() for part in full_name.split()) if full_name else entry.get('user') or '-'


def reviewer_title_filter(entry):
    """Full name (or username) and date of a review entry, for hover text."""
    if not entry:
        return ''
    return f"{entry.get('full_name') or entry.get('user')}, {(entry.get('timestamp') or '')[:10]}"


def qc_reviewer_filter(sample):
    """The QC history entry where someone set the sample's current QC status, if it was recorded and not an automatic reset."""
    history = sample.get('qc_history') or []
    if history and history[-1].get('status') == sample.get('qc') and not history[-1].get('reason'):
        return history[-1]
    return None


def flag_reviewers_filter(sample):
    """The history entry that last added each current flag, by (species, flag), replaying additions and removals."""
    reviewers = {}
    for entry in sample.get('species_flag_history') or []:
        key = (entry.get('species'), entry.get('flag'))
        if entry.get('action') == 'added':
            reviewers[key] = entry
        elif entry.get('action') == 'removed':
            reviewers.pop(key, None)
    current = {(species, 'top_hit') for species in sample.get('flagged_top_hits') or []}
    current |= {(species, 'contaminant') for species in sample.get('flagged_contaminants') or []}
    return {key: entry for key, entry in reviewers.items() if key in current}


def comments_filter(sample, kind=None):
    """The sample's comments, oldest first, optionally only those of one type (qc or general)."""
    entries = sample.get('comments') if isinstance(sample.get('comments'), list) else []
    entries = [entry for entry in entries if isinstance(entry, dict) and (kind is None or entry.get('type', 'qc') == kind)]
    return sorted(entries, key=lambda entry: entry.get('timestamp') or '')
