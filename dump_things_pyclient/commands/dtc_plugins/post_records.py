import json
import logging
import sys
from itertools import count

import rich_click as click
from rich.console import Console
from rich.progress import track

from ...communicate import (
    HTTPError,
    curated_write_record,
    collection_write_record,
    get_session, curated_read_record_with_pid, incoming_read_record_with_pid,
)
from .common.prefix import de_prefix
from .common.record_comparer import RecordComparer


subcommand_name = 'post-records'

logger = logging.getLogger('post-records')

console = Console(file=sys.stderr)


@click.command(short_help='Post records to an inbox or the curated area of a dump-things collection')
@click.pass_obj
@click.argument(
    'service_url',
    metavar='SERVICE_URL',
)
@click.argument(
    'collection',
    metavar='COLLECTION',
)
@click.argument(
    'cls',
    metavar='CLASS',
)
@click.option(
    '--curated',
    default=False,
    is_flag=True,
    help='store record directly in curated area instead of an inbox. (Note: requires a token with curator rights)'
)
@click.option(
    '--author_id',
    metavar='AUTHOR_ID',
    default=None,
    help='if --curated is provided, specify an author ID that will be stored in the audit log for the posted change (AUTHOR_ID must not contain whitespace).'
)
@click.option(
    '--ignore-errors',
    default=False,
    is_flag=True,
    help='ignore errors when posting a record and continue with remaining records',
)
@click.option(
    '--only-if-modifying',
    help='if provided, and if `--curated` is provided,  a record will only be '
         'posted, if it does not yet exist '
         'in the destination, or if the posted record modifies the existing '
         'record (to ignore certain record entries, for example, `annotations`, '
         'when comparing records, use the option --jsonpath-spec).',
    default=False,
    is_flag=True,
)
@click.option(
    '--jsonpath-spec',
    metavar='IGNORE_SPEC',
    help='a jsonpath-expression that defines record-attributes, that should be '
         'ignored when checking for existing records. Every element that matches '
         'the expression will be ignored when comparing records (for a '
         'description of the specification syntax check the documentation of '
         'https://pypi.org/project/jsonpath-ng/). For example, to ignore '
         '`annotations` use `--jsonpath_spec "annotations"`.',
    default=None,
    is_flag=False,
)
@click.option(
    '--dry-run', '-d',
    help='if provided, do not alter any data, instead print what would be done',
    default=False,
    is_flag=True,
)
def cli(
        obj,
        service_url,
        collection,
        cls,
        curated,
        author_id,
        ignore_errors,
        only_if_modifying,
        jsonpath_spec,
        dry_run,
):
    """Read records of class CLASS from standard input and store them in
    the collection COLLECTION on the service SERVICE_URL. Records should be
    provided in JSON-lines format. Note: if CLASS is `*` post-records will try
    to infer the class from a `schema_type` property in the input records.
    Otherwise, all records are
    assumed to be of class CLASS. In this case, to submit records of multiple
    classes, the
    subcommand has to be invoked multiple times, once for each class.

    If the `--curated`-option is provided, the records will be stored directly
    in the curated area of the collection without any alterations, i.e, no
    annotations will be added.

    If no `--curated`-option is provided, the record will be stored in the
    inbox of the user that is associated with the token, and the record will be
    annotated with the submission time and the user that performed
    the submission.

    If any record could not be posted, error information about the failing pids
    will be written to stdout in JSON Lines format (one line per faulty record).

    A token is required and will be used to authenticate the requests.
    If the `--curated`-option is provided, the token must have
    curator-rights."""
    sys.exit(
        post_records(
            obj,
            service_url,
            collection,
            cls,
            curated,
            author_id,
            ignore_errors,
            only_if_modifying,
            jsonpath_spec,
            dry_run,
        )
    )


def post_records(
        obj,
        service_url,
        collection,
        cls,
        curated,
        author_id,
        ignore_errors,
        only_if_modifying,
        jsonpath_spec,
        dry_run,
) -> int:
    token = obj
    if token is None:
        console.print('[red]Error[/red]: No token provided')
        return 1

    if curated:
        write_record = curated_write_record
        keyword_args = {'author_id': author_id}
    else:
        write_record = collection_write_record
        keyword_args = {}

    record_comparer = None
    if only_if_modifying:
        if not curated:
            console.print('[yellow]Warning[/yellow]: ignoring --only-if-modifying because --curated was not provided')
        else:
            record_comparer = RecordComparer(jsonpath_spec=jsonpath_spec)
    else:
        if jsonpath_spec:
            console.print('[yellow]Warning[/yellow]: ignoring --jsonpath-spec because --only-if-modifying was not provided')

    failed = []
    session = get_session()
    for index, line in zip(count(), track(sys.stdin, console=console)):

        try:
            record = json.loads(line)
        except Exception as e:
            _handle_json_load_error(failed, index, line, e)
            if ignore_errors:
                continue
            break

        if cls == '*':
            class_name = get_class_from_record(record)
            if class_name is None:
                _handle_schema_type_error(failed, index, record)
                if ignore_errors:
                    continue
                break
        else:
            class_name = cls

        if record_comparer:
            existing_record = curated_read_record_with_pid(
                service_url=service_url,
                collection=collection,
                pid=record['pid'],
                token=token,
                session=session,
            )
            if existing_record:
                if record_comparer.is_equal(existing_record, record):
                    console.print(f'skipping writing of record [green]{record["pid"]}[/green] because a matching record already exists')
                    continue

        if dry_run:
            if curated:
                console.print(f'[DRY_RUN]:WRITE record [green]"{record["pid"]}"[/green] of class "{class_name}" to curated area of collection "{collection}" on "{service_url}"')
            else:
                console.print(f'[DRY_RUN]:WRITE record [green]"{record["pid"]}"[/green] of class "{class_name}" to token-associated incoming area of collection "{collection}" on "{service_url}"')
            continue

        try:
            write_record(
                service_url=service_url,
                collection=collection,
                class_name=class_name,
                record=record,
                token=token,
                session=session,
                **keyword_args,
            )
        except HTTPError as e:
            _handle_http_error(failed, index, line, e)
            if ignore_errors:
                continue
            break
        except Exception as e:
            console.print(
                f'[red]Error: writing record #{index} with pid {record["pid"]} failed[/red]: {e}',
            )
            raise

    if failed:
        click.echo('\n'.join(failed))
        return 1
    return 0


def _handle_json_load_error(
        container: list,
        index: int,
        line: str,
        exc: Exception,
):
    console.print(f'[red]Error[/red]: error loading line [red]#{index}[/red]: {line}')
    container.append(
        json.dumps(
            {
                'status': 'json_load_error',
                'index': index,
                'json': line,
                'detail': str(exc),
            }
        )
    )


def _handle_http_error(
        container: list,
        index: int,
        line: str,
        exc: HTTPError,
):
    console.print(f'[red]Error[/red]: error writing line [red]#{index}[/red]: {line}')
    container.append(
        json.dumps(
            {
                'status': 'http_error',
                'index': index,
                'json': line,
                'url': exc.request.url,
                'http_status': exc.response.status_code,
                'http_response': exc.response.text,
            }
        )
    )


def _handle_schema_type_error(
        container: list,
        index: int,
        record: dict,
):
    console.print(f'[red]Error[/red]: no `schema type` in record [red]#{index}[/red], pid: [red]{record["pid"]}[/red]')
    container.append(
        json.dumps(
            {
                'status': 'class_reading_error',
                'pid': record['pid'],
                'record': record,
                'message': f'could not get class from record {record["pid"]}',
            }
        )
    )


def get_class_from_record(record: dict) -> str | None:
    if 'schema_type' in record:
        return de_prefix(record['schema_type'])
    return None
