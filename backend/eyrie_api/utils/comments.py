"""Sample comments: one list of entries, each a QC or general comment."""

from datetime import datetime
from typing import Any, Dict, List, Optional

COMMENT_TYPES = ('qc', 'general')


def timestamp_text(value: Any) -> Optional[str]:
    return value.isoformat() if isinstance(value, datetime) else value


def normalised_comments(comments: Any, timestamp: Any = None) -> List[Dict[str, Any]]:
    """Comments as a list of typed entries, converting the old {'qc': [...], 'other': '...'} shape.

    The old general comment had no author or time, so it gets no user and the given timestamp.
    """
    if isinstance(comments, list):
        return [{'type': 'qc', **entry} for entry in comments if isinstance(entry, dict)]
    if not isinstance(comments, dict):
        return []
    entries = [{**entry, 'type': 'qc'} for entry in comments.get('qc') or [] if isinstance(entry, dict)]
    other = comments.get('other')
    if isinstance(other, str) and other.strip():
        entries.append({'type': 'general', 'comment': other.strip(), 'user': None, 'full_name': None, 'timestamp': timestamp_text(timestamp)})
    return entries
