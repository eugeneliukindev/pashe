set shell := ["bash", "-eu", "-o", "pipefail", "-c"]
set minimum-version := '1.55.0' # of this setting; the attributes below are older
set positional-arguments # an argument goes as "$@", never into the text of a command
set script-interpreter := ['bash', '-euo', 'pipefail']

export UV_NO_SYNC := '1'

# each starts a Redis and a cluster in Docker: more of them wait on Docker instead of running tests
processes := '4'

# the modules written by hand for each side, each as name_async.py beside its twin name_sync.py, as asyncio and threads do their work their own ways; unasyncd makes the rest
# of the sync side. pyproject.toml repeats them where TOML can read no variable: pydoclint, unasyncd
handwritten := 'side cache/loads cache/background_tasks locks/lock backends/near/subscription backends/redis/pubsub backends/memcached/connections'

# the tests of races and timing, by the words their names use: what test-flaky runs again and again
races := 'flight or cancel or invalidat or lock or slow or background or thread or revalidate or during_a_copy or probe or concurrent or waiter or processes or timeout'

[default]
[private]
help:
    @just --list --unsorted

[doc('Install every dependency group and extra')]
[group('dev')]
install *args:
    uv sync --all-groups --all-extras "$@"

[doc('Regenerate the sync side, then format the code')]
[group('dev')]
fmt:
    # before unasyncd: the order of the async side is what unasyncd copies to the sync one
    uv run ordnung format --quiet
    # unasyncd exits 1 when it rewrote a file: that is what we asked for here.
    -just unasyncd
    uv run ruff format
    uv run ruff check --fix
    uv run tombi format

[doc('Run every check that takes no Docker: the linters, the type checkers and the dependencies')]
[group('dev')]
[parallel]
check: lint types deps

[doc('Run everything: the checks, the docs and their links, the examples, and every session of nox')]
[group('dev')]
all: check docs docs-links doctest examples nox

[doc('Run every linter, one recipe each')]
[group('lint')]
lint: unasyncd _linters

# apart from unasyncd, which writes the files these read
[parallel]
[private]
_linters: ruff ordnung flake8 pydoclint slotscheck import-linter deptry dead-fixtures typos rumdl tombi actionlint zizmor

[doc('Generate the sync side from the async one; exits 1 when it rewrote a file, so a stale side fails')]
[group('lint: code')]
unasyncd:
    # without --force it trusts its record of the last run, and passes a generated file edited since
    uv run unasyncd --quiet --force

[doc('Lint and check the format of the code with ruff')]
[group('lint: code')]
ruff:
    uv run ruff check --exit-non-zero-on-fix
    uv run ruff format --check --diff
    # preview rules, so apart, and over src: no name of another module that starts with _, as tests take, and no
    # Returns of a function that returns nothing, which pydoclint sees in part
    uv run ruff check --preview --select PLC2701,DOC202 src

[doc('Check the order of the members of the modules and classes with ordnung')]
[group('lint: code')]
ordnung:
    uv run ordnung check --output-format concise

[doc('Run wemake-python-styleguide and the plugins of flake8 that ruff has no rules for')]
[group('lint: code')]
flake8:
    uv run flake8 src
    # the exclude of the generated twins matches these by name even when they are given: none for them
    uv run flake8 --exclude= {{ replace_regex(prepend('src/pashe/_internal/', handwritten), '(\S+)', '${1}_sync.py') }}

[doc('Check that the docstrings match the signatures')]
[group('lint: code')]
pydoclint:
    uv run pydoclint --quiet src

[doc('Check the __slots__ of every class')]
[group('lint: code')]
slotscheck:
    uv run slotscheck -m pashe

[doc('Check that the modules import one another in the allowed directions')]
[group('lint: code')]
import-linter:
    uv run lint-imports

[doc('Check that the dependencies are declared as they are imported')]
[group('lint: code')]
deptry:
    uv run deptry src

[doc('Find fixtures of the tests that no test uses')]
[group('lint: code')]
dead-fixtures:
    uv run pytest --dead-fixtures -p no:randomly --quiet

[doc('Find typos with typos')]
[group('lint: text')]
typos:
    uv run typos

[doc('Lint the Markdown of the docs and the README with rumdl')]
[group('lint: text')]
rumdl:
    uv run rumdl check docs README.md

[doc('Check the format of the TOML files, and lint them')]
[group('lint: config')]
tombi:
    uv run tombi format --check
    uv run tombi lint

[doc('Lint the GitHub workflows with actionlint')]
[group('lint: config')]
actionlint:
    uv run actionlint

[doc('Audit the GitHub workflows for security with zizmor')]
[group('lint: config')]
zizmor:
    uv run zizmor --no-progress .github

[doc('Run every type checker, one recipe each')]
[group('types')]
[parallel]
types: mypy basedpyright pyrefly

[doc('Check the types with mypy, strict')]
[group('types')]
mypy:
    uv run mypy src tests benchmarks noxfile.py

[doc('Check the types with basedpyright, strict')]
[group('types')]
basedpyright:
    uv run basedpyright

[doc('Check the types with pyrefly, strict')]
[group('types')]
pyrefly:
    uv run pyrefly check

[doc('Validate the lock file and the installed dependencies, and look for known vulnerabilities in them')]
[group('dependencies')]
deps:
    uv lock --check
    uv pip check
    uv audit --locked --preview-features audit-command  # the OSV database: every group and extra the lock holds

[doc('Run every test, then the examples of the docstrings and of the docs; reports in coverage/')]
[group('test')]
[no-exit-message]
test *args: && doctest examples
    # each line of the report names the tests that ran it: coverage/html shows them by a line
    uv run pytest -n {{ processes }} --cov --cov-context=test --cov-report=term --cov-report=xml --cov-report=html \
        --junitxml=coverage/junit.xml "$@"
    # strict-no-cover reads the data with a config of its own, which does not know data_file
    COVERAGE_FILE=coverage/.coverage uv run strict-no-cover

[doc('Run the unit tests: memory alone, no Docker, in seconds')]
[group('test')]
[no-exit-message]
test-unit *args:
    uv run pytest -n {{ processes }} -m unit "$@"

[doc('Run the tests over real servers, files and libraries, the contract of the backends among them; Docker starts them')]
[group('test')]
[no-exit-message]
test-integration *args:
    uv run pytest -n {{ processes }} -m "contract or integration" "$@"

[doc('Run only the tests the changes since the last run touch; the first run takes them all')]
[group('test')]
[no-exit-message]
test-changed *args:
    # testmon follows the lines each test runs, in one process: xdist would split what it records
    uv run pytest -p no:randomly --testmon "$@"

[doc('Run the examples of the docstrings; the async side is generated into the sync one and checked there')]
[group('test')]
[no-exit-message]
doctest:
    # an example over memory stands for a shared server, as in the tests; with no coverage, -W may import pashe
    # GLIDE installs only before Python 3.15: nox -s glide runs its examples
    uv run pytest -p no:randomly -W ignore::pashe.errors.OneProcessWarning --doctest-modules src/pashe \
        $(find src/pashe/_internal -name '*_sync.py' | sed 's/^/--ignore=/; s/_sync\.py$/_async.py/') \
        --ignore=src/pashe/contrib/glide.py --ignore=src/pashe/_internal/backends/glide
    # the modules of the async side written by hand have no generated twin to check them in
    uv run pytest -p no:randomly -W ignore::pashe.errors.OneProcessWarning --doctest-modules {{ replace_regex(prepend('src/pashe/_internal/', handwritten), '(\S+)', '${1}_async.py') }}

[doc('Run every example of the docs')]
[group('test')]
[no-exit-message]
examples:
    uv run pytest tests/docs/examples

[doc('Run the tests of races and timing many times each over xdist, to catch one that passes by luck; after a change to them')]
[group('test')]
test-flaky runs='100' *args:
    uv run pytest -n {{ processes }} -p no:randomly --flake-finder --flake-runs={{ runs }} -k '{{ races }}' "${@:2}"

[doc('Run the sessions of noxfile.py, as the jobs of CI do')]
[group('test')]
[arg('session', help='a session or a run of one, such as servers or "servers(valkey-9)"; every one without it')]
[arg('args', help='arguments of pytest, in place of the paths of the tests')]
[no-exit-message]
nox session='' *args:
    uv run nox ${1:+--session "$1"} -- "${@:2}"

[doc('Measure the codecs, the compressors, a cached call, and the same call with cashews and aiocache; Redis starts in Docker')]
[group('test')]
[script]
bench *args:
    # a Redis of its own, gone when the run ends; pyperf runs each benchmark in processes of its own
    container="$(docker run --detach --rm --publish 127.0.0.1::6379 redis:8.10.3-alpine)"
    trap 'docker stop "$container" >/dev/null' EXIT
    port="$(docker port "$container" 6379/tcp | head -n 1 | cut -d: -f2)"
    rm -f benchmarks/results.json  # pyperf adds to a file it finds
    # a worker of pyperf takes no variable of the environment unless named
    PYTHONPATH=. PASHE_BENCH_REDIS="redis://127.0.0.1:$port/0" uv run python -m benchmarks.bench \
        --inherit-environ=PYTHONPATH,PASHE_BENCH_REDIS -o benchmarks/results.json "$@"
    uv run python -m benchmarks.report benchmarks/results.json

[doc('Serve the documentation with live reload')]
[group('docs')]
docs-serve:
    uv run zensical serve

[doc('Build the documentation into site/; a warning fails the build')]
[group('docs')]
docs:
    uv run zensical build --clean --strict

[doc('Check every link of the docs and the docstrings')]
[group('docs')]
docs-links:
    uv run lychee --no-progress --extensions md,py docs src

[doc('Find what breaks the public API since the last release')]
[group('release')]
[script]
api-changes:
    tag="$(git describe --tags --abbrev=0 --match 'v[0-9]*' 2>/dev/null)" || { echo 'no release to compare with yet'; exit 1; }
    uv run griffe check pashe --search src --against "$tag"

[doc('Build the sdist and the wheel into dist/, check what PyPI reads of them, and import the wheel alone')]
[group('release')]
build:
    uv build
    uvx twine@7.0.0 check --strict dist/*
    uv run --isolated --no-project --with dist/*.whl python -c "import pashe; print(pashe.__version__)"
