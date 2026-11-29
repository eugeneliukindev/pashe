"""The tests over each axis of the matrix, one session per axis, from the run every change needs to the rarest.

1. ``tests``: each Python pashe supports, with uv.lock and the default servers, and the coverage.
2. ``dependencies``: the lowest versions the floors allow over the oldest servers, on the lowest
   Python, and the newest versions past the lock, on the highest one.
3. ``servers``: each other Redis, Valkey or Dragonfly and its cluster, with uv.lock.
4. ``free_threaded``: each Python without the GIL, with uv.lock.

Each axis varies alone, the others at their base. None touches .venv or uv.lock: nox makes each
environment under .nox and installs into it. Run a session for all of its runs, such as
``nox -s dependencies``, or one run, such as ``nox -s tests-3.12``, ``nox -s "dependencies(lowest)"``,
``nox -s "servers(valkey-9)"`` or ``nox -s free_threaded-3.14t``; arguments after ``--`` go to pytest
in place of the paths of the tests. CI runs each run as a job, and each blocks.
"""

import sys
from pathlib import Path
from typing import Final, Literal

import nox

# nox puts the project on no path, and the catalog of the servers lives in the harness of the tests
sys.path.insert(0, str(Path(__file__).parent))
from tests.harness.catalog import MEMCACHED, REDIS

nox.needs_version = "==2026.10.20"  # the version pyproject.toml pins: another one is refused at once
nox.options.default_venv_backend = "uv"
nox.options.sessions = []  # each runs when named: every one takes Docker for Redis
nox.options.error_on_missing_interpreters = True
nox.options.error_on_external_run = True

type Resolution = Literal["lowest-direct", "highest"]  # the strategies of uv: the floors of the direct ones, the newest

_PYPROJECT: Final = nox.project.load_toml("pyproject.toml")
_PYTHONS: Final = nox.project.python_versions(_PYPROJECT)  # the classifiers: every Python pashe supports
_TESTS: Final = ("tests", "docs/examples")
_PROCESSES: Final = "4"  # as processes in the justfile


@nox.session(python=_PYTHONS)
def tests(session: nox.Session) -> None:
    """Run the tests on a Python pashe supports, with the locked versions and the default servers, and their coverage."""
    _sync(session)
    _pytest(session, REDIS.default, MEMCACHED.default, "--cov", "--cov-report=term")
    # strict-no-cover reads the data with a config of its own, which does not know data_file
    session.run("strict-no-cover", env={"COVERAGE_FILE": "coverage/.coverage"})


# an old redis-py meets an old server at a user who upgrades neither: the floors run on the oldest of both
@nox.session
@nox.parametrize(
    ("python", "resolution", "redis", "memcached"),
    [
        (_PYTHONS[0], "lowest-direct", REDIS.lowest, MEMCACHED.lowest),
        (_PYTHONS[-1], "highest", REDIS.default, MEMCACHED.default),  # the servers of every other run: one axis
    ],
    ids=["lowest", "highest"],
)
def dependencies(
    session: nox.Session,
    *,
    resolution: Resolution,
    redis: str,
    memcached: str,
) -> None:
    """Run the tests with the lowest versions the floors allow, or the newest the upper bounds allow, past the lock."""
    # the extras and the tests, resolved afresh from pyproject.toml; the lock is not read
    session.install(f"--resolution={resolution}", "-e", ".[all]", "--group", "test")
    session.run("uv", "pip", "list", external=True)  # what the run took, for the log
    _pytest(session, redis, memcached)


@nox.session(python=_PYTHONS[-1])
@nox.parametrize("server", REDIS.others, ids=REDIS.others)
def servers(session: nox.Session, server: str) -> None:
    """Run the tests over a Redis, Valkey or Dragonfly server and its cluster, with the locked versions."""
    _sync(session)
    _pytest(session, server, MEMCACHED.default)


@nox.session(python=["3.14t", "3.15t"])
def free_threaded(session: nox.Session) -> None:
    """Run the tests on a Python without the GIL, with the locked versions."""
    _sync(session, "--no-install-package", "orjson")  # orjson has no build for a Python without the GIL
    _pytest(session, REDIS.default, MEMCACHED.default, env={"PYTHON_GIL": "0"})


def _sync(session: nox.Session, *args: str) -> None:
    # the versions of uv.lock, into the environment of the session instead of .venv
    session.run_install(
        "uv",
        "sync",
        "--locked",
        "--all-extras",
        "--group",
        "test",
        *args,
        env={"UV_PROJECT_ENVIRONMENT": session.virtualenv.location},
        external=True,
    )


def _pytest(
    session: nox.Session,
    redis: str,
    memcached: str,
    *options: str,
    env: dict[str, str] | None = None,
) -> None:
    # every run names its servers, so the log tells what it ran over; then the paths of the tests,
    # or the arguments after --, which name their own
    session.run(
        "pytest",
        "-n",
        _PROCESSES,
        "--redis-server",
        redis,
        "--memcached-server",
        memcached,
        *options,
        *(session.posargs or _TESTS),
        env=env,
    )
