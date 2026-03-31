from __future__ import annotations

from jsonpath_ng import (
    parse,
    jsonpath,
)


JSON = dict[str, 'JSON'] | list['JSON'] | int | str | float | bool | None


class RecordComparer:
    """Compare dictionaries, ignoring specified elements

    `RecordComparer` compares two dictionaries, ignoring the elements that
    are specified by `jsonpath_spec`.

    The comparator uses `jsonpath-ng` (`https://pypi.org/project/jsonpath-ng/`).
    All elements that match the expression in `jsonpath_spec` will be removed
    before comparing two records (the specification language is defined in the
    jsonpath-ng documentation).

    Given the dictionary `r = {'key_1': {'key_1_1': 11, 'key_1_2': 22}}`, the
    specification `'key_1.key_1_2'` matches `r['key_1']['key_1_2']`. This
    entry will be ignored during comparison. Therefore, the two records:

        `r1 = {'key_1': {'key_1_1': 11, 'key_1_2': 22}}`
        `r2 = {'key_1': {'key_1_1': 11, 'key_1_2': 44}}`

    with `jsonpath_spec`: `key_1.key_1_2`, `r1` and `r2` are considered to
    be equal. For example, to ignore `annotations` when comparing two
    dictionaries, `jsonpath_spec` should be `'annotations'`.
    """
    def __init__(
            self,
            *,
            jsonpath_spec: str | None = None,
    ):
        self.expr = None if jsonpath_spec is None else parse(jsonpath_spec)

    def is_equal(
            self,
            record_a: dict,
            record_b: dict,
    ) -> bool:
        if self.expr:
            return self.expr.filter(
                lambda _: True,
                record_a,
            ) == self.expr.filter(
                lambda _: True,
                record_b,
            )
        return record_a == record_b
