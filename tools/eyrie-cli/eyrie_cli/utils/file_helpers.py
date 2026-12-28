"""File helper utilities."""

import os
from pathlib import Path
from typing import Optional


def find_file(seqrun_path: Path, directory: str, filename: Optional[str]) -> Optional[str]:
    """
    Find a file based on directory and filename.
    
    Args:
        seqrun_path: Base sequencing run path
        directory: Directory name relative to seqrun_path
        filename: Name of the file to find
        
    Returns:
        Relative path to the file if found, None otherwise
    """
    if not filename:
        return None
    file_path = seqrun_path / directory / filename
    if file_path.is_file():
        return os.path.relpath(file_path, seqrun_path)
    print(f"⚠ Warning: {file_path} not found, uploading without it")
    return None
