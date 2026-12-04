"""The tests over each axis of the matrix, one session per axis, from the run every change needs to the rarest.

1. ``tests``: each Python pashe supports, with uv.lock and the default servers, and the coverage.
2. ``dependencies``: the lowest versions the floors allow over the oldest servers, on the lowest
   Python, and the newest versions past the lock, on the highest one.
3. ``servers``: each other server of tests/harness/catalog.py, a cluster being one, with uv.lock.
4. ``free_threaded``: each Python without the GIL, with uv.lock.
5. ``glide``: the types and the examples of the modules over GLIDE, on the newest Python it has a build for.
6. ``no_servers``: the tests that take no server, for macOS and Windows, which have no Docker: the newest Python
   with and without the GIL, and the oldest with the floors of the dependencies.

Each axis varies alone, the others at their base. None touches .venv or uv.lock: nox makes each
environment under .nox and installs into it. Run a session for all of its runs, such as
``nox -s dependencies``, or one run, such as ``nox -s tests-3.12``, ``nox -s "dependencies(lowest)"``,
``nox -s "servers(valkey-9)"`` or ``nox -s free_threaded-3.14t``; arguments after ``--`` go to pytest
in place of the paths of the tests. CI runs each run as a job, and each blocks: ``no_servers`` on macOS and
Windows, the rest on Linux.
"""

import dataclasses
import sys
from pathlib import Path
from typing import Final, Literal

import nox

# nox puts the project on no path, and the catalog of the servers lives in the harness of the tests
sys.path.insert(0, str(Path(__file__).parent))
from tests.harness.catalog import CLUSTERS, DEFAULT, LOWEST, MEMCACHED, POSTGRES, REDIS, Servers

nox.needs_version = "==2026.10.20"
nox.options.default_venv_backend = "uv"
nox.options.error_on_missing_interpreters = True
nox.options.error_on_external_run = True

_PYPROJECT: Final = nox.project.load_toml("pyproject.toml")
_PYTHONS: Final = nox.project.python_versions(_PYPROJECT)
# the classifiers name the builds without the GIL too, such as 3.14t: those run in free_threaded, as they lack some
# builds the others install
_GIL_PYTHONS: Final = [python for python in _PYTHONS if not python.endswith("t")]
_FREE_THREADED_PYTHONS: Final = [python for python in _PYTHONS if python.endswith("t")]
_TESTS: Final = ("tests",)
_GLIDE_MODULES: Final = (  # the checks of the other Pythons leave them out
    "src/pashe/contrib/glide.py",
    "src/pashe/_internal/backends/glide/backend_async.py",
    "src/pashe/_internal/backends/glide/backend_sync.py",
)
_PROCESSES: Final = "4"  # as processes in the justfile
# none has a build for a Python without the GIL: psycopg then takes the libpq of the system, and pywin32, of the
# client of Docker on Windows, is needed by no test that runs there
_NO_FREE_THREADED_BUILD: Final = (
    "--no-install-package",
    "pywin32",
    "--no-install-package",
    "orjson",
    "--no-install-package",
    "psycopg-binary",
    "--no-install-package",
    "valkey-glide",
    "--no-install-package",
    "valkey-glide-sync",
)
_OTHERS: Final = [
    nox.param(option, server, id=server)
    for option, names in (
        ("redis", REDIS),
        ("cluster", CLUSTERS),
        ("memcached", MEMCACHED),
        ("postgres", POSTGRES),
    )
    for server in names
    if server not in (DEFAULT.redis, DEFAULT.cluster, DEFAULT.memcached, DEFAULT.postgres)
]

type Resolution = Literal["lowest-direct", "highest"]


@nox.session(python=_GIL_PYTHONS)
def tests(session: nox.Session) -> None:
    """Run the tests on a Python pashe supports, with the locked versions and the default servers, and their coverage."""
    _sync(session)
    _pytest(session, DEFAULT, "--cov", "--cov-report=term")
    # strict-no-cover reads the data with a config of its own, which does not know data_file
    session.run("strict-no-cover", env={"COVERAGE_FILE": "coverage/.coverage"})


# an old redis-py meets an old server at a user who upgrades neither: the floors run on the oldest of both
@nox.session
@nox.parametrize(
    ("python", "resolution", "taken"),
    [
        (_GIL_PYTHONS[0], "lowest-direct", LOWEST),
        (_GIL_PYTHONS[-1], "highest", DEFAULT),
    ],
    ids=["lowest", "highest"],
)
def dependencies(
    session: nox.Session,
    *,
    resolution: Resolution,
    taken: Servers,
) -> None:
    """Run the tests with the lowest versions the floors allow, or the newest the upper bounds allow, past the lock."""
    # the extras and the tests, resolved afresh from pyproject.toml; the lock is not read
    session.install(f"--resolution={resolution}", "-e", ".[all]", "--group", "test")
    session.run("uv", "pip", "list", external=True)
    _pytest(session, taken)


@nox.session(python=_GIL_PYTHONS[-1])
@nox.parametrize(("option", "server"), _OTHERS)
def servers(session: nox.Session, option: str, server: str) -> None:
    """Run the tests that take a server over one the other sessions leave out, with the locked versions."""
    _sync(session)
    _pytest(session, dataclasses.replace(DEFAULT, **{option: server}), "-m", option)


@nox.session(python=_FREE_THREADED_PYTHONS)
def free_threaded(session: nox.Session) -> None:
    """Run the tests on a Python without the GIL, with the locked versions."""
    _sync(session, *_NO_FREE_THREADED_BUILD)
    _pytest(session, DEFAULT, env={"PYTHON_GIL": "0"})


# macOS and Windows runners have no Docker: they run what needs none, on the newest Python with and without the GIL,
# and on the oldest with the floors of the dependencies
@nox.session
@nox.parametrize(
    ("python", "free_threaded", "resolution"),
    [
        (_GIL_PYTHONS[-1], False, None),
        (_FREE_THREADED_PYTHONS[-1], True, None),
        (_GIL_PYTHONS[0], False, "lowest-direct"),
    ],
    ids=["newest", "free-threaded", "lowest"],
)
def no_servers(
    session: nox.Session,
    *,
    free_threaded: bool,
    resolution: Resolution | None,
) -> None:
    """Run the tests that take no server, with the locked versions or the floors of the dependencies."""
    if resolution is None:
        _sync(session, *(_NO_FREE_THREADED_BUILD if free_threaded else ()))
    else:
        session.install(f"--resolution={resolution}", "-e", ".[all]", "--group", "test")
    _pytest(session, DEFAULT, "-m", "not server", env={"PYTHON_GIL": "0"} if free_threaded else None)


@nox.session(python="3.14")
def glide(session: nox.Session) -> None:
    """Check the types and run the examples of the modules over GLIDE, which has no build for Python 3.15."""
    _sync(session, "--group", "typing")
    session.run("mypy", *_GLIDE_MODULES)
    session.run("pytest", "-p", "no:randomly", "--doctest-modules", *_GLIDE_MODULES)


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
    taken: Servers,
    *options: str,
    env: dict[str, str] | None = None,
) -> None:
    # every run names its servers, so the log tells what it ran over; then the paths of the tests,
    # or the arguments after --, which name their own
    session.run(
        "pytest",
        "-n",
        _PROCESSES,
        f"--redis={taken.redis}",
        f"--cluster={taken.cluster}",
        f"--memcached={taken.memcached}",
        f"--postgres={taken.postgres}",
        *options,
        *(session.posargs or _TESTS),
        env=env,
    )
