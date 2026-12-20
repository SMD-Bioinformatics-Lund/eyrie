"""Links given in a request, which someone else may have written."""

import re
from typing import Optional

LOCAL_PATH = re.compile(r'/(?![/\\])[^\x00-\x1f]*')


def local_path(url: Optional[str]) -> Optional[str]:
    """url if it is a path on this site, else None. Browsers take //host and /\\host for another site."""
    return url if url and LOCAL_PATH.fullmatch(url) else None
