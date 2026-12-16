"""Click parameter types shared by command modules."""

from __future__ import annotations

from pathlib import Path

import click
from click.shell_completion import CompletionItem

from sink.errors import SinkError
from sink.runtime import Runtime


class ServerName(click.ParamType[str]):
    """A server-name argument with completion support.

    Conversion is deliberately permissive.  ``sink file`` treats an unknown
    single token as a filename, so this type cannot validate against the
    configured servers.  It only marks the position as a good place to
    complete configured server names.
    """

    name = "server"

    def convert(
        self,
        value: str,
        param: click.Parameter | None,
        ctx: click.Context | None,
    ) -> str:
        """Return the token unchanged."""
        del param, ctx
        return value

    def shell_complete(
        self,
        ctx: click.Context,
        param: click.Parameter,
        incomplete: str,
    ) -> list[CompletionItem]:
        """Return configured server names for Click's own completion."""
        del param
        runtime = (
            ctx.obj
            if isinstance(ctx.obj, Runtime)
            else Runtime.create(cwd=Path.cwd())
        )
        try:
            servers = runtime.config.servers
        except SinkError:
            return []
        return [
            CompletionItem(name)
            for name in sorted(servers)
            if name.startswith(incomplete)
            and not any(character.isspace() for character in name)
        ]
