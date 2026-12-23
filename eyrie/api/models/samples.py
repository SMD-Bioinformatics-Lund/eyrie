from pydantic import BaseModel, ConfigDict
from typing import Optional, List, Dict, Any, Literal, Union
from datetime import datetime

class QCUpdate(BaseModel):
    qc: str
    comment: Optional[str] = None          # plain text; backend stamps user + timestamp

class CommentUpdate(BaseModel):
    type: Literal['qc', 'general'] = 'qc'
    comment: Optional[str] = None
    qc_comment: Optional[str] = None
    other: Optional[str] = None

class CategoryUpdate(BaseModel):
    category: Literal['production', 'validation', 'test']

class SpeciesFlagsUpdate(BaseModel):
    flagged_contaminants: Optional[List[str]] = None
    flagged_top_hits: Optional[List[str]] = None

class SampleCreate(BaseModel):
    sample_name: str
    sample_id: str
    sequencing_run_id: str
    lims_id: str
    classification: str = "16S"
    pipeline_software: Optional[str] = "trana"
    qc: str = "unprocessed"
    comments: Optional[Union[List[Dict[str, Any]], Dict[str, Any]]] = None
    files: Optional[Dict[str, Any]] = None
    taxonomic_data: Optional[Dict[str, Any]] = None
    flagged_contaminants: List[str] = []
    flagged_top_hits: List[str] = []
    nanoplot: Optional[Dict[str, Any]] = None
    classification_qc: Optional[Dict[str, Any]] = None
    spike: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None

class SampleUpdate(BaseModel):
    """Fields a PATCH may change. QC, comments and flags have their own endpoints, which record who changed them,
    and results are replaced by re-uploading, which resets QC when they change."""
    model_config = ConfigDict(extra='forbid')

    sample_name: Optional[str] = None
    lims_id: Optional[str] = None
    classification: Optional[str] = None
    pipeline_software: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None
