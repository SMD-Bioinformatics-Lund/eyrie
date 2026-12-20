import os
from concurrent.futures import ThreadPoolExecutor

import pytest
from pymongo import MongoClient

from eyrie.api.database import sample_operations
from eyrie.api.database.seqrun_operations import upsert_seqrun
from eyrie.api.database.user_operations import create_user
from eyrie.api.database.utils import get_database
from eyrie.api.models.auth import UserCreate

USER = {'username': 'reviewer'}
SPECIES = [f'Species {number}' for number in range(8)]


def at_once(function, values):
    def attempt(value):
        try:
            return function(value)
        except Exception as error:
            return error
    with ThreadPoolExecutor(len(values)) as pool:
        return list(pool.map(attempt, values))


@pytest.mark.parametrize('collection, key, create', [
    ('samples', 'sample_id', lambda name: sample_operations.create_sample({'sample_id': name})),
    ('samples', 'sample_id', lambda name: sample_operations.upsert_sample({'sample_id': name}, USER)),
    ('seqruns', 'sequencing_run_id', lambda name: upsert_seqrun({'sequencing_run_id': name})),
    ('users', 'username', lambda name: create_user(UserCreate(username=name, email='a@b.c', password='secret'))),
])
def test_the_same_new_document_is_created_once(database, collection, key, create):
    get_database()
    for name in ('a', 'b', 'c'):
        at_once(create, [name] * 8)
        assert getattr(database, collection).count_documents({key: name}) == 1


@pytest.mark.parametrize('flag', [
    lambda species: sample_operations.flag_contaminant('s1', species, USER),
    lambda species: sample_operations.mark_sample_species('s1', [species], 'contaminant', USER),
])
def test_flags_set_at_once_are_all_kept(database, flag):
    sample_operations.create_sample({'sample_id': 's1', 'flagged_contaminants': None})
    assert at_once(flag, SPECIES) == [True] * len(SPECIES)
    sample = sample_operations.find_sample('s1')
    assert sorted(sample['flagged_contaminants']) == SPECIES
    assert sorted(entry['species'] for entry in sample['species_flag_history']) == SPECIES


def test_a_reupload_keeps_the_qc_history_in_step_with_simultaneous_qc(database):
    hits = lambda abundance: {'taxonomic_data': {'hits': [{'species': 'Escherichia coli', 'abundance': abundance}]}}
    sample_operations.create_sample({'sample_id': 's1', 'qc': 'passed', **hits(0.1)})
    at_once(lambda number: sample_operations.upsert_sample({'sample_id': 's1', **hits(number / 10)}, USER) if number % 2
            else sample_operations.update_sample_qc('s1', 'passed', None, USER), range(2, 10))
    sample = sample_operations.find_sample('s1')
    assert sample['qc'] == sample['qc_history'][-1]['status']


def test_a_database_that_already_has_duplicates_still_works(database):
    MongoClient(os.environ['MONGO_URI'], directConnection=True).eyrie.samples.insert_many([{'sample_id': 's1'}, {'sample_id': 's1'}])
    assert len(sample_operations.get_all_samples()) == 2
