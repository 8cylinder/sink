"""Hidden commands that support shell completion."""

import click

from sink.cli import CONTEXT_SETTINGS, AppCommand, AppGroup, cli
from sink.errors import SinkError
from sink.runtime import Runtime


@cli.group(
    "completions",
    hidden=True,
    context_settings=CONTEXT_SETTINGS,
    cls=AppGroup,
)
def completions() -> None:
    """[Group] Completion support."""


@completions.command(
    "servers",
    hidden=True,
    context_settings=CONTEXT_SETTINGS,
    cls=AppCommand,
)
@click.pass_obj
def servers(rt: Runtime) -> None:
    """Print configured server names, one per line.

    This is an internal query for the generated bash completion script.  It
    stays quiet when there is no usable project so a tab press never prints
    an error.
    """
    try:
        config = rt.config
    except SinkError:
        return
    for name in sorted(config.servers):
        if not any(character.isspace() for character in name):
            click.echo(name)
