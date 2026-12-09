"""Bash completion generation, installation, and tab-time queries."""

from __future__ import annotations

import os
import shlex
import subprocess
from pathlib import Path

import click
import pytest

from sink.cli import cli
from sink.completions import (
    completion_path,
    generate_bash,
    install_bash_completion,
)
from sink.params import ServerName
from sink.runtime import Runtime


def _run_completion(
    tmp_path: Path,
    words: list[str],
    *,
    servers: list[str] | None = None,
) -> set[str]:
    """Source the generated script and return COMPREPLY for ``words``."""
    script = tmp_path / "sink.bash"
    script.write_text(generate_bash(cli, "sink", "0.3.0"))
    env = os.environ.copy()
    if servers is not None:
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir(exist_ok=True)
        shim = bin_dir / "sink"
        shim.write_text(
            "#!/usr/bin/env bash\n"
            + "".join(
                f"printf '%s\\n' {shlex.quote(name)}\n" for name in servers
            )
        )
        shim.chmod(0o755)
        env["PATH"] = f"{bin_dir}{os.pathsep}{env['PATH']}"
    array = " ".join(shlex.quote(word) for word in words)
    command = f"""
    source {shlex.quote(str(script))}
    cd {shlex.quote(str(tmp_path))}
    COMP_WORDS=({array})
    COMP_CWORD=$((${{#COMP_WORDS[@]}} - 1))
    _sink_complete
    printf '%s\\n' "${{COMPREPLY[@]}}"
    """
    result = subprocess.run(
        ["bash", "-c", command],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    return {line for line in result.stdout.splitlines() if line}


def test_destination_uses_first_bash_completion_entry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    monkeypatch.setenv("BASH_COMPLETION_USER_DIR", f":{first}:{second}")

    path = completion_path("sink")

    assert path.parent.parent.parent == first
    assert path.name == "sink.bash"


def test_destination_falls_back_to_xdg(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("BASH_COMPLETION_USER_DIR", raising=False)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg"))

    path = completion_path("sink")

    assert path == (
        tmp_path / "xdg" / "bash-completion" / "completions" / "sink.bash"
    )


def test_installer_writes_a_script(tmp_path: Path) -> None:
    script = tmp_path / "bash-completion" / "completions" / "sink.bash"
    old = os.environ.get("BASH_COMPLETION_USER_DIR")
    os.environ["BASH_COMPLETION_USER_DIR"] = str(tmp_path)
    try:
        installed = install_bash_completion(cli, "sink", "0.3.0")
    finally:
        if old is None:
            os.environ.pop("BASH_COMPLETION_USER_DIR", None)
        else:
            os.environ["BASH_COMPLETION_USER_DIR"] = old

    assert installed == script
    assert installed.stat().st_mode & 0o777 == 0o644
    text = installed.read_text()
    assert "python" not in text.lower()
    assert text.count("completions servers") == 1
    assert "_sink_complete" in text


def test_generated_script_is_valid_bash(tmp_path: Path) -> None:
    path = tmp_path / "sink.bash"
    path.write_text(generate_bash(cli, "sink", "0.3.0"))

    result = subprocess.run(
        ["bash", "-n", str(path)],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr


def test_completion_suggests_commands_and_options(tmp_path: Path) -> None:
    path = tmp_path / "sink.bash"
    path.write_text(generate_bash(cli, "sink", "0.3.0"))
    command = f"""
    source {path}
    COMP_WORDS=(sink --col)
    COMP_CWORD=1
    _sink_complete
    printf '%s\\n' "${{COMPREPLY[@]}}"
    """
    result = subprocess.run(
        ["bash", "-c", command],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert "--color" in result.stdout.splitlines()
    assert "dev" not in result.stdout.splitlines()

    command = f"""
    source {path}
    COMP_WORDS=(sink --color "")
    COMP_CWORD=2
    _sink_complete
    printf '%s\\n' "${{COMPREPLY[@]}}"
    """
    result = subprocess.run(
        ["bash", "-c", command],
        capture_output=True,
        text=True,
        check=False,
    )
    assert {"auto", "always", "never"} <= set(result.stdout.splitlines())


def test_completion_does_not_offer_parent_options_after_subcommand(
    tmp_path: Path,
) -> None:
    path = tmp_path / "sink.bash"
    path.write_text(generate_bash(cli, "sink", "0.3.0"))
    command = f"""
    source {path}
    COMP_WORDS=(sink db --f)
    COMP_CWORD=2
    _sink_complete
    printf '%s\\n' "${{COMPREPLY[@]}}"
    """
    result = subprocess.run(
        ["bash", "-c", command],
        capture_output=True,
        text=True,
        check=False,
    )

    assert "--filename-only" in result.stdout.splitlines()
    assert "--color" not in result.stdout.splitlines()


def test_completion_offers_put_and_pull(tmp_path: Path) -> None:
    assert {"put", "pull"} <= _run_completion(tmp_path, ["sink", "db", ""])
    assert {"put", "pull"} <= _run_completion(tmp_path, ["sink", "file", ""])


def test_completion_offers_server_names(tmp_path: Path) -> None:
    servers = ["dev", "staging"]
    positions = [
        ["sink", "db", "put", ""],
        ["sink", "file", "put", ""],
        ["sink", "ssh", ""],
        ["sink", "diff", ""],
        ["sink", "check", ""],
        ["sink", "check", "dev", ""],
    ]

    for words in positions:
        assert set(servers) <= _run_completion(
            tmp_path, words, servers=servers
        ), words


def test_completion_counts_positionals_after_options(tmp_path: Path) -> None:
    servers = ["dev", "staging"]

    assert set(servers) <= _run_completion(
        tmp_path, ["sink", "file", "--real", "put", ""], servers=servers
    )
    assert set(servers) <= _run_completion(
        tmp_path,
        ["sink", "db", "pull", "--tag", "release", ""],
        servers=servers,
    )


def test_completion_offers_files_at_path_arguments(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("<h1>demo</h1>\n")
    servers = ["dev"]

    assert "index.html" in _run_completion(
        tmp_path, ["sink", "file", "put", "dev", ""], servers=servers
    )
    assert "index.html" in _run_completion(
        tmp_path, ["sink", "db", "put", "dev", ""], servers=servers
    )


def test_completion_keeps_options_when_typing_a_dash(tmp_path: Path) -> None:
    result = _run_completion(tmp_path, ["sink", "check", "-"], servers=["dev"])

    assert "--required" in result


def test_server_name_type_completes_from_the_project(project_factory) -> None:
    project_factory(extra_servers={"prod": {"root": "/var/www/prod"}})
    argument = click.Argument(["server"], type=ServerName())
    ctx = click.Context(cli, obj=Runtime.create())

    everything = ServerName().shell_complete(ctx, argument, "")
    partial = ServerName().shell_complete(ctx, argument, "p")

    assert [item.value for item in everything] == ["dev", "prod"]
    assert [item.value for item in partial] == ["prod"]


def test_server_name_type_is_quiet_outside_a_project(tmp_path: Path) -> None:
    argument = click.Argument(["server"], type=ServerName())

    assert (
        ServerName().shell_complete(
            click.Context(cli, obj=Runtime.create(cwd=tmp_path)),
            argument,
            "",
        )
        == []
    )
    assert ServerName().shell_complete(click.Context(cli), argument, "") == []
