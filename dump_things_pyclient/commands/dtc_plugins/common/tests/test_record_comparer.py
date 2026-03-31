
from ..record_comparer import RecordComparer


def test_example():
    jsonpath_spec = 'key_1.key_1_2'
    comparer = RecordComparer(jsonpath_spec=jsonpath_spec)
    r1 = {'key_1': {'key_1_1': 11, 'key_1_2': 22}}
    r2 = {'key_1': {'key_1_1': 11, 'key_1_2': 44}}
    assert comparer.is_equal(r1, r2) is True, f'Unexpected non-equal result for {r1!r} =({jsonpath_spec})= {r2!r} wi'


def test_index():
    jsonpath_spec = 'a.[1].b'
    comparer = RecordComparer(jsonpath_spec=jsonpath_spec)
    assert comparer.is_equal(
        {'a': [{'b': 1, 'x': 2}, {'b': 3, 'y': 4}]},
        {'a': [{'b': 1, 'x': 2}, {'y': 4}]}
    )


def test_wildcard_index():
    jsonpath_spec = 'a.[*].b'
    comparer = RecordComparer(jsonpath_spec=jsonpath_spec)
    assert comparer.is_equal(
        {'a': [{'b': 1, 'x': 2}, {'b': 3, 'y': 4}]},
        {'a': [{'x': 2}, {'y': 4}]}
    )
