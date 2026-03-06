import json

import yaml
from click.testing import CliRunner

from dump_things_pyclient.commands.dtc import cli


def test_dtc_version():
    runner = CliRunner()
    result = runner.invoke(cli, ['version'])
    assert result.exit_code == 0


def test_dtc_post_get(dump_things_service):
    port, store = dump_things_service

    records = tuple(
        {"pid": f"test:person_{i}", "given_name": f"gustav_{i}", "family_name": f"maler_{i}"}
        for i in range(5)
    )

    runner = CliRunner()
    result = runner.invoke(
        cli,
        ['--token=basic_access', 'post-records', f'http://127.0.0.1:{port}', 'collection_1', 'Person'],
        input='\n'.join(
            json.dumps(record, ensure_ascii=False) for record in records
        ) + '\n'
    )
    assert result.exit_code == 0
    print(result.output)

    # Check on disk, read all records from disk, check for annotations,
    # delete their annotations, and ensure that all records from `records`
    # are in there.
    inbox = store / 'incoming' / 'tester' / 'Person'
    disk_records = tuple(
        yaml.load(yaml_file.read_text(), Loader=yaml.SafeLoader)
        for yaml_file in inbox.glob('**/*.yaml')
    )
    for record in disk_records:
        assert 'annotations' in record

    cleaned_disk_record = tuple(
        {k: v for k, v in r.items() if k not in ('annotations', 'schema_type')}
        for r in disk_records
    )

    assert all(r in cleaned_disk_record for r in records)

    # Check via get-records, this might return more than
    result = runner.invoke(
        cli,
        ['--token=basic_access', 'get-records', f'http://127.0.0.1:{port}', 'collection_1'],
    )
    assert result.exit_code == 0
    returned_records = tuple(json.loads(line) for line in result.output.splitlines())
    assert len(returned_records) == len(records)

    # This assertion relies on the fact that the result of get-records is
    # ordered by PID. This is the case because the server does order the
    # results by PID (by default).
    assert all(
        r[0] == {k: v for k, v in r[1].items() if k not in ('annotations', 'schema_type')}
        for r in zip(records, returned_records)
    )
