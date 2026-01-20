import importlib
import pkgutil
from pathlib import Path

import click


dtc_plugins_dir = Path(__file__).parent / 'dtc_plugins'


def load_subcommands(group):
    """Load all sub-command plugins and register them with the group"""

    for module_info in pkgutil.iter_modules([dtc_plugins_dir]):
        module = importlib.import_module(
            '.' + module_info.name,
            package='dump_things_pyclient.commands.dtc_plugins',
            )
        command_name = getattr(module, 'sub_command_name')
        group.add_command(cmd=getattr(module, 'cli'), name=command_name)


@click.group()
@click.option('--token', envvar='DTC_TOKEN', default=None)
@click.option('--debug', envvar='DTC_DEBUG', default=False, is_flag=True, help='show debug output')
@click.pass_context
def cli(ctx, token, debug):
    ctx.obj = (token, debug)


load_subcommands(cli)


if __name__ == '__main__':
    cli()
