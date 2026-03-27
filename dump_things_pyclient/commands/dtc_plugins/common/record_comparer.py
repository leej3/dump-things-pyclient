from __future__ import annotations


JSON = dict[str, 'JSON'] | list['JSON'] | int | str | float | bool | None


class RecordComparer:
    """Compare dictionaries, ignoring specified elements

    `RecordComparer` compares two dictionaries, ignoring the elements that
    are specified by `ignore_spec`.

    The specification defines a path from the
    "root" of the dictionary, by specifying dictionary keys or list indices.
    Keys and indices are separated by a dot, i.e., by `.` Indices can be
    integers or `*`. `*` matches any index. For example:

    Given the dictionary `r = {'key_1': {'key_1_1': 11', 'key_1_2': 22}}`, the
    specification `'key_1.key_1_2'` matches `r['key_1']['key_2']`. This
    entry will be ignored during comparison. Therefore, the comparison of
    the two records:

        `r1 = {'key_1': {'key_1_1': 11, 'key_1_2': 22}}`
        `r2 = {'key_1': {'key_1_1': 11, 'key_1_2': 44}}`

    with ignore_spec: `key_1.key_1_2`, `r1` and `r2` are considered to
    be equal. For example, to ignore `annotations` when comparing two
    dictionaries, `ignore_spec` should be `'annotations'`.

    Indices are specified by `'[<index>]'`, where `<index>` is either an
    integer or `*`. For example, the comparison of the two records:

        `r3 = {'a': [{'b': 1, 'x': 2}, {'b': 3, 'y': 4}]}`
        `r4 = {'a': [{'b': 1, 'x': 2}, {'y': 4}]}`

    with ignore_spec: `a.[1].b` would yield `True`, i.e., the two records are
    considered as equal.

    With `ignore_spec`: `a.[*].b`, `r3` would be considered to be equal to:

        `{'a': [{'x': 2}, {'y': 4}]}`

    because all `b`-keys in elements of `r3['a']` would be deleted.

    Note: ignore_specs only work reliably, if the dictionary keys do not
    contain `.` or `[`.
    """
    def __init__(
            self,
            *,
            ignore_spec: str | None = None,
    ):
        self.key_list = None if not ignore_spec else ignore_spec.split('.')

    def is_equal(
            self,
            record_a: JSON,
            record_b: JSON,
    ) -> bool:
        if self.key_list:
            return self.clean(record_a, []) == self.clean(record_b, [])
        return record_a == record_b

    def clean(
            self,
            record: JSON,
            path: list,
    ) -> JSON:
        if isinstance(record, dict):
            return {
                k: self.clean(v, path + [k])
                for k, v in record.items()
                if not self.matches(path + [k])
            }
        elif isinstance(record, list):
            return [
                self.clean(e, path + [f'[{i}]'])
                for i, e in enumerate(record)
                if not self.matches(path + [f'[{i}]'])
            ]
        return record

    @staticmethod
    def remove_empty_structures(
            record: JSON,
    ) -> JSON:
        if isinstance(record, dict):
            return {
                k: v for k, v in record.items() if v not in ({}, [])
            }
        elif isinstance(record, list):
            return [
                e for e in record if e not in ({}, [])
            ]
        return record

    def matches(
            self,
            path: list[str],
    ) -> bool:
        """Match path to self.key_list. All elements must match"""
        if len(path) < len(self.key_list):
            return False

        for element, key in zip(path, self.key_list):
            if element[0] == '[' and key[0] == '[':
                if key[1] == '*':
                    continue
                elif key[1:-1] != element[1:-1]:
                    return False
            elif element != key:
                return False
        return True
