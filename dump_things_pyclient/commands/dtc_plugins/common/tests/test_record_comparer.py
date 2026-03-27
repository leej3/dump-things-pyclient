
from ..record_comparer import RecordComparer



def test_example():
    ignore_spec = 'key_1.key_1_2'
    comparer = RecordComparer(ignore_spec=ignore_spec)
    r1 = {'key_1': {'key_1_1': 11, 'key_1_2': 22}}
    r2 = {'key_1': {'key_1_1': 11, 'key_1_2': 44}}
    assert comparer.is_equal(r1, r2) is True, f'Unexpected non-equal result for {r1!r} =({ignore_spec})= {r2!r} wi'


def test_remove_empty_structures():
    comparer = RecordComparer()
    assert comparer.remove_empty_structures({'b': 1, 'a': {}}) == {'b': 1}


def test_index():
    ignore_spec = 'a.[1].b'
    comparer = RecordComparer(ignore_spec=ignore_spec)
    assert comparer.is_equal(
        {'a': [{'b': 1, 'x': 2}, {'b': 3, 'y': 4}]},
        {'a': [{'b': 1, 'x': 2}, {'y': 4}]}
    )


def test_wildcard_index():
    ignore_spec = 'a.[*].b'
    comparer = RecordComparer(ignore_spec=ignore_spec)
    assert comparer.is_equal(
        {'a': [{'b': 1, 'x': 2}, {'b': 3, 'y': 4}]},
        {'a': [{'x': 2}, {'y': 4}]}
    )
