import click

@click.command()
@click.argument('service')
@click.argument('collection')
def cli(service, collection):
    click.echo('read pages {service} {collection}'.format(service=service, collection=collection))

sub_command_name = 'read-pages'
