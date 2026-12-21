"""Taxonomic abundance parsing functionality."""

import csv
import glob
import math
from pathlib import Path
from typing import Dict, List, Optional

from ..models import TaxonomicAbundance

REQUIRED_COLUMNS = ('tax_id', 'abundance', 'species')
SUMMARY_ROWS = ('unmapped', 'mapped_unclassified', 'mapped_filtered', 'unassigned')
ROUNDING_TOLERANCE = 1e-6


def parse_number(row: Dict[str, str], column: str, maximum: float = math.inf) -> float:
    try:
        number = float(row[column])
    except ValueError:
        number = math.nan
    if not (math.isfinite(number) and 0 <= number <= maximum):
        raise ValueError(f"invalid {column} '{row[column]}'")
    return number


def parse_row(row: Dict[str, str]) -> Optional[TaxonomicAbundance]:
    """The organism in a rel-abundance row, or None for a row that counts unclassified reads."""
    if None in row or None in row.values():
        raise ValueError("the number of values differs from the header")
    if row['tax_id'] in SUMMARY_ROWS:
        return None
    for column in ('tax_id', 'species'):
        if not row[column].strip():
            raise ValueError(f"no {column}")

    return TaxonomicAbundance(
        tax_id=row['tax_id'],
        abundance=parse_number(row, 'abundance', maximum=1 + ROUNDING_TOLERANCE),
        species=row['species'],
        genus=row.get('genus', ''),
        family=row.get('family', ''),
        order=row.get('order', ''),
        **{'class': row.get('class', '')},  # Using dict unpacking for 'class'
        phylum=row.get('phylum', ''),
        superkingdom=row.get('superkingdom', ''),
        estimated_counts=parse_number(row, 'estimated counts') if 'estimated counts' in row else 0,
        contamination=row.get('contamination', '').lower() in ['true', '1', 'yes', 'contamination']
    )


class TaxonomicParser:
    """Parser for taxonomic abundance data."""

    def __init__(self, seqrun_path: Path):
        self.seqrun_path = seqrun_path

    def parse_rel_abundance(self, results_config) -> List[TaxonomicAbundance]:
        """Parse relative abundance TSV file."""
        pattern = str(self.seqrun_path / results_config.directory / results_config.rel_abundance_file)
        matching_files = [pattern] if Path(pattern).is_file() else sorted(glob.glob(pattern))

        if not matching_files:
            raise FileNotFoundError(f"No rel-abundance file matches {pattern}")
        if len(matching_files) > 1:
            names = ', '.join(Path(name).name for name in matching_files)
            raise ValueError(f"Several rel-abundance files match {pattern}: {names}. Set rel_abundance_file to one of them.")

        abundance_file = Path(matching_files[0])
        rows_read = 0
        abundances = []

        with open(abundance_file, 'r') as f:
            reader = csv.DictReader(f, delimiter='\t')

            if not reader.fieldnames:
                raise ValueError(f"{abundance_file} is empty")
            missing = [column for column in REQUIRED_COLUMNS if column not in reader.fieldnames]
            if missing:
                raise ValueError(f"{abundance_file} has no {', '.join(missing)} column")

            for row in reader:
                try:
                    taxa = parse_row(row)
                except ValueError as error:
                    raise ValueError(f"{abundance_file} line {reader.line_num}: {error}") from error
                rows_read += 1
                if taxa:
                    abundances.append(taxa)

        # Emu always writes a row for the reads it could not classify, even when it finds no organisms
        if not rows_read:
            raise ValueError(f"{abundance_file} has a header but no rows")

        return sorted(abundances, key=lambda taxa: taxa.abundance, reverse=True)
