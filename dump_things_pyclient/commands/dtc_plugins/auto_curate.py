import json
import logging
import re
import subprocess
import sys
from itertools import chain
from pathlib import Path
from typing import (
    cast,
    Iterable,
)

import rich_click as click
from requests import Session
from rich.console import Console
from rich.progress import track

from ...communicate import (
    HTTPError,
    curated_read_record_with_pid,
    curated_write_record,
    get_session,
    incoming_delete_record,
    incoming_read_labels,
    incoming_read_records,
)


subcommand_name = 'auto-curate'

logger = logging.getLogger('auto-curate')

console = Console(file=sys.stderr)
stl_info = False


@click.command(short_help='Move records from inbox to curate area of a collection')
@click.pass_obj
@click.argument(
    'service_url',
    metavar='SERVICE_URL',
)
@click.argument(
    'collection',
    metavar='COLLECTION',
)
@click.option(
    '--destination-service-url',
    metavar='DEST_SERVICE_URL',
    help='select a different dump-thing-service, i.e. not SERVICE_URL, as destination for auto-curated records (the default is SERVICE_URL)',
)
@click.option(
    '--destination-collection',
    metavar='DEST_COLLECTION',
    help='select a different collection, i.e. not COLLECTION, as destination for auto-curated records',
)
@click.option(
    '--destination-token',
    metavar='DEST_TOKEN',
    help='if provided, this token will be used the authenticate against DEST_SERVICE_URL, which defaults to SERVICE_URL (the default is the token provided via --token)',
)
@click.option(
    '--create-change-set',
    metavar='CHANGE_SET_DIR',
    help='write a change set to the specified directory instead of modifying data on a server. A change set contains all changes that would be performed in the destination collection (as git-repo with modifications). '
         '`annotations` are not included in the modifications, but are stored separately in the change set directory. If the directory does not exist, it will be created. Specifying an existing directory that is not empty is an error',
    type=click.Path(
        exists=False,
        file_okay=False,
        dir_okay=True,
        writable=True,
        allow_dash=False,
        path_type=Path,
    ),
)
@click.option(
    '--post-change-set',
    metavar='CHANGE_SET_DIR',
    help='read the change set at CHANGE_SET_DIR and post it to the curated area of the given destination server and collection (--post-change-set and '
         '--create-change-set are mutually exclusive)',
    type=click.Path(
        exists=True,
        file_okay=False,
        dir_okay=True,
        writable=True,
        allow_dash=False,
        path_type=Path,
    ),
)
@click.option(
    '--add-annotations',
    help='add annotations when posting a change set. By default the annotations will not be added to the records that are posted. If --post-change-set is not provided, this flag is ignored',
    default=False,
    is_flag=True,
)
@click.option(
    '--pid', '-p',
    metavar='PID',
    help='if provided, process only records that match the given PIDs. NOTE: matching does not involve CURIE-resolution',
)
@click.option(
    '--exclude', '-e',
    help='exclude an inbox on the source collection (repeatable)',
    multiple=True,
)
@click.option(
    '--include', '-i',
    help='process only the given inbox, all other inboxes are ignored (repeatable, -e/--exclude is applied after inclusion)',
    multiple=True,
)
@click.option(
    '--list-labels', '-l',
    help='list the inbox labels of the given source collection, do not perform any curation',
    default=False,
    is_flag=True,
)
@click.option(
    '--list-records', '-r',
    help='list records in the inboxes of the given source collection, do not perform any curation',
    default=False,
    is_flag=True,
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
        destination_service_url,
        destination_collection,
        destination_token,
        create_change_set,
        post_change_set,
        add_annotations,
        pid,
        exclude,
        include,
        list_labels,
        list_records,
        dry_run,
):
    """Automatically move records from the incoming areas of the collection
    COLLECTION in the service SERVICE_URL to the curated area of the same
    collection, or to the curated area of another collection, possibly on
    another service.

    A token is required and will be used to authenticate the requests.
    The token must have curator-rights."""
    try:
        sys.exit(
            auto_curate(
                obj,
                service_url,
                collection,
                destination_service_url,
                destination_collection,
                destination_token,
                create_change_set,
                post_change_set,
                add_annotations,
                pid,
                exclude,
                include,
                list_labels,
                list_records,
                dry_run,
            )
        )
    except HTTPError as e:
        console.print(
            f'[red]Error[/red]: {e}: {e.response.text}',
        )
    sys.exit(1)


def auto_curate(
        obj,
        service_url,
        collection,
        destination_service_url,
        destination_collection,
        destination_token,
        create_change_set,
        post_change_set,
        add_annotations,
        pid,
        exclude,
        include,
        list_labels,
        list_records,
        dry_run,
):
    curator_token = obj

    if curator_token is None:
        console.print(f'[red]Error[/red]: no token was provided (use --token or DTC_TOKEN environment variable)')
        return 1

    if create_change_set:
        if post_change_set:
            console.print(f'[red]Error[/red]: --create-change-set and --post-change-set must not be specified together')
            return 1

        if list_labels or list_records:
            console.print(f'[red]Error[/red]: --create-change-set cannot be combined with --list-labels or --list-records')
            return 1

        if create_change_set.exists():
            if tuple(create_change_set.glob('*')) != tuple():
                console.print(f'[red]Error[/red]: {create_change_set} already exists and is not empty')
                return 1
        else:
            if dry_run:
                console.print(f'[DRY_RUN]:INITIALIZING GIT REPO: {create_change_set}')
            else:
                create_change_set.mkdir()
                subprocess.run(['git', 'init', str(create_change_set)], check=1)

    if post_change_set:
        if list_labels or list_records:
            console.print(f'[red]Error[/red]: --post-change-set cannot be combined with --list-labels or --list-records')
            return 1

    if destination_collection is None:
        destination_collection = collection

    if destination_service_url is None:
        destination_service_url = service_url

    if destination_token is None:
        destination_token = curator_token

    session = get_session()

    if post_change_set:
        result = _post_change_set(
            post_change_set,
            destination_service_url=destination_service_url,
            destination_collection=destination_collection,
            destination_token=destination_token,
            add_annotations=add_annotations,
            dry_run=dry_run,
            session=session,
        )
        return result

    output = None

    # If --list-labels and --list-records are provided, keep only the latter,
    # because it includes listing of labels
    if list_records:
        if list_labels:
            console.print(f'[yellow]Warning[/yellow]: `-l/--list-labels` and `-r/--list-records` defined, ignoring `-l/--list-labels`')
            list_labels = False
        output = {}

    if list_labels:
        output = []

    all_labels = incoming_read_labels(
        service_url=service_url,
        collection=collection,
        token=obj,
        session=session,
    )
    for label in all_labels:
        if include and label not in include:
            logger.debug('ignoring non-included incoming label: %s', label)
            continue

        if label in exclude:
            logger.debug('ignoring excluded incoming label: %s', label)
            continue

        if list_labels:
            output.append(label)
            continue

        record_source = incoming_read_records(
            service_url=service_url,
            collection=collection,
            label=label,
            token=obj,
            session=session,
        )

        # Get the first entry to find the total number of records in the
        # incoming area `label`.
        try:
            first_record, _, _, _, total = next(record_source)
        except StopIteration:
            console.print(f'no records in incoming area [green]{label}[/green], skipping it')
            continue

        # Create a source that returns the first entry, all remaining entries,
        # and tracks progress.
        final_record_source = track(
            chain(
                [(first_record, None, None, None, None)],
                cast(Iterable, record_source),
            ),
            description=f'processing [green]{label}[/green]',
            total=total,
            console=console,
        )

        if create_change_set:
            result = _update_change_set(
                source=final_record_source,
                change_set=create_change_set,
                label=label,
                destination_service_url=destination_service_url,
                destination_collection=destination_collection,
                destination_token=destination_token,
                pid=pid,
                dry_run=dry_run,
                session=session,
            )
            return result

        elif list_records:
            output[label] = [record for record, _, _, _, _, in final_record_source]
            list_records()

        else:
            result = _curate_records(
                final_record_source,
                service_url,
                collection,
                label,
                curator_token,
                destination_service_url,
                destination_collection,
                destination_token,
                pid,
                dry_run,
                session,
            )
            if result != 0:
                return result

    if output is not None:
        click.echo(json.dumps(output, ensure_ascii=False))

    return 0


def _curate_records(
        source: Iterable,
        service_url: str,
        collection: str,
        label: str,
        curator_token: str,
        destination_service_url: str,
        destination_collection: str,
        destination_token: str,
        pid: str | None,
        dry_run: bool,
        session: Session,
) -> int:
    for record, _, _, _, _ in source:
        if pid:
            if record['pid'] not in pid:
                logger.debug(
                    'ignoring record with non-matching pid: %s',
                    record['pid'])
                continue

        class_name = _get_class_name(record)
        if class_name is None:
            console.print(f'[yellow]Warning[/yellow]: could not determine class in record [yellow]{record["pid"]}[/yellow], ignoring it.')
            continue

        if dry_run:
            console.print(f'[DRY_RUN]:WRITE record [green]"{record["pid"]}"[/green] of class "{class_name}" to collection "{destination_collection}" on "{destination_service_url}"')
            console.print(f'[DRY_RUN]:DELETE record [green]"{record["pid"]}"[/green] from inbox "{label}" of collection "{collection}" on "{service_url}"')
            continue

        # Store record in destination collection
        try:
            curated_write_record(
                service_url=destination_service_url,
                collection=destination_collection,
                class_name=class_name,
                record=record,
                token=destination_token,
                session=session,
            )
        except HTTPError as e:
            console.print(
                f'[red]Error[/red]: writing record with pid [green]{record["pid"]}[/green] failed: {e}: {e.response.text}',
            )
            return 1

        # Delete record from incoming area
        try:
            incoming_delete_record(
                service_url=service_url,
                collection=collection,
                label=label,
                pid=record['pid'],
                token=curator_token,
                session=session,
            )
        except HTTPError as e:
            console.print(
                f'[red]Error[/red]: deleting record with pid [green]{record["pid"]}[/green] failed: {e}: {e.response.text}',
            )
            return 1
    return 0


def _get_class_name(record: dict) -> str | None:
    """Get the class name from the `schema_type` attribute.

    This requires that the schema type is either stored in the record or that
    the store has a "Schema Type Layer", i.e., the store type is
    `record_dir+stl`, or `sqlite+stl`.
    """
    try:
        return re.search('([_A-Za-z0-9]*$)', record['schema_type']).group(0)
    except (IndexError, KeyError):
        global stl_info
        console.print(f'[yellow]Warning[/yellow]: ignoring record with pid [yellow]{record["pid"]}[/yellow] because `schema_type` attribute is missing.')
        if not stl_info:
            console.print(
                '         [yellow]Please ensure that `schema_type` is stored in the records. Note: '
                'if the incoming area store has a backend with a "Schema Type Layer", i.e., '
                '"record_dir+stl" or "sqlite+stl", `schema_type` will not be stored on persistent '
                'storage and will not be returned when retrieving records from the incoming area.'
                'dump-things-service circumvents the "Schema Type Layer" on curator access, i.e., '
                'on access to incoming areas and on access to the curated area. Therefore it '
                'might return records without `schema_type` attributes on curator access to '
                'incoming areas or curated areas. To be consistent, it might be a good idea to '
                'NOT use a "Schema Type Layer" in collections that shall be auto-curated, but '
                'store `schema_type`-attributes in all records.[/yellow]',
            )
            stl_info = True
        return None


def _update_change_set(
        source: Iterable,
        change_set: Path,
        label: str,
        destination_service_url: str,
        destination_collection: str,
        destination_token: str,
        pid: str,
        dry_run: bool,
        session: Session,
) -> int:
    label_dir = change_set / 'records' / label
    annotation_dir = change_set / 'annotations' / label
    if dry_run:
        console.print(f'[DRY_RUN]:CREATING LABEL DIRECTORY: {label_dir}')
    else:
        label_dir.mkdir(parents=True, exist_ok=True)

    if dry_run:
        console.print(f'[DRY_RUN]:CREATING ANNOTATION DIRECTORY: {annotation_dir}')
    else:
        annotation_dir.mkdir(parents=True, exist_ok=True)

    for record, _, _, _, _ in source:
        if pid:
            if record['pid'] not in pid:
                logger.debug(
                    'ignoring record with non-matching pid: %s',
                    record['pid'])
                continue

        class_name = _get_class_name(record)
        if class_name is None:
            continue

        file_path = label_dir / _pid_to_filename(record['pid'])
        annotation_path = annotation_dir / _pid_to_filename(record['pid'])

        # Fetch the current curated record from the destination, delete its
        # annotations, write it to a file, and add the file to git.
        existing_record = curated_read_record_with_pid(
            service_url=destination_service_url,
            collection=destination_collection,
            pid=record['pid'],
            token=destination_token,
            session=session,
        )
        if existing_record:
            existing_record.pop('annotations', None)
            if dry_run:
                console.print(f'[DRY_RUN]:STORE existing record [green]"{record["pid"]}"[/green] of class "{class_name}" from curated area at "{file_path.resolve()}"')
            else:
                file_path.write_text(
                    json.dumps(existing_record, ensure_ascii=False) + '\n',
                    encoding='utf8'
                )
        else:
            if dry_run:
                console.print(f'[DRY_RUN]:STORE "null" at "{file_path.resolve()}"')
            else:
                file_path.write_text('null\n')

        if dry_run:
            console.print(f'[DRY_RUN]:GIT ADD {file_path}')
        else:
            subprocess.run(['git', 'add', str(file_path)], cwd=change_set, check=True)

        # Write the new record without annotations to disk
        annotations = record.pop('annotations', None)
        if dry_run:
            console.print(f'[DRY_RUN]:STORE new record [green]"{record["pid"]}"[/green] of class "{class_name}" from inbox {label} at "{file_path.resolve()}"')
        else:
            file_path.write_text(
                json.dumps(record, ensure_ascii=False) + '\n',
                encoding='utf8'
            )
        if dry_run:
            console.print(f'[DRY_RUN]:STORE annotations for record [green]"{record["pid"]}"[/green] of class "{class_name}" from curated area at "{annotation_path.resolve()}"')
        else:
            annotation_path.write_text(
                json.dumps(annotations, ensure_ascii=False) + '\n',
                encoding='utf8'
            )

    if dry_run:
        console.print(f'[DRY_RUN]:GIT COMMIT in {change_set}')
    else:
        subprocess.run(['git', 'commit', '-m', 'commit curated state'], cwd=change_set, check=True)
    return 0


def _pid_to_filename(pid: str) -> str:
    return pid.replace('-', '--').replace('/', '-_')


def _post_change_set(
        post_change_set: Path,
        destination_service_url: str,
        destination_collection: str,
        destination_token: str,
        add_annotations: bool,
        dry_run: bool,
        session: Session,
):
    for match in post_change_set.glob('records/*/*'):
        try:
            record = json.loads(match.read_text())
        except json.JSONDecodeError as jde:
            console.print(f'[yellow]Warning[/yellow]: JSON error: {jde} at [yellow]{match}[/yellow], ignoring it.')
            continue

        label, file_name = match.parts[-2:]
        if add_annotations:
            annotation_file = post_change_set / 'annotations' / label / file_name
            try:
                annotations = json.loads(annotation_file.read_text())
            except json.JSONDecodeError as jde:
                console.print(f'[yellow]Warning[/yellow]: JSON error: {jde} at [yellow]{annotation_file}[/yellow], ignoring record.')
                continue
            record['annotations'] = annotations

        class_name = _get_class_name(record)
        if class_name is None:
            console.print(f'[yellow]Warning[/yellow]: could not determine class of record [yellow]{record["pid"]}[/yellow], ignoring it.')
            continue

        if dry_run:
            console.print(f'[DRY_RUN]:WRITE record [green]"{record["pid"]}"[/green] of class "{class_name}" to collection "{destination_collection}" on "{destination_service_url}"')
            continue

        # Store record in destination collection
        try:
            curated_write_record(
                service_url=destination_service_url,
                collection=destination_collection,
                class_name=class_name,
                record=record,
                token=destination_token,
                session=session,
            )
        except HTTPError as e:
            console.print(
                f'[red]Error[/red]: writing record with pid [green]{record["pid"]}[/green] failed: {e}: {e.response.text}',
            )
            return 1

    return 0
