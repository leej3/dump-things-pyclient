import click

@click.command()
@click.argument('service')
@click.argument('collection')
def cli(service, collection):
    click.echo('auto curate')

sub_command_name = 'auto-curate'
