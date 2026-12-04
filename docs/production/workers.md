# Workers and fork

A server of many processes, such as gunicorn, uvicorn with `--workers`, uWSGI or Celery, forks its workers from one
process. A fork copies that process: its objects, and the sockets they hold open, which the copies then share. It
copies no thread but the one that forked.

## The rule

Make the cache anywhere, such as at the top of a module, but call it in the workers alone.

A cache connects on its first call. So a cache that a process made and never called holds no socket, and its workers
share nothing: each one connects on its own first call, or as its lifespan opens the cache.

## What breaks

A cache called in the process that forks, before the fork, holds open sockets and running threads there.

!!! danger "A call before the fork mixes up answers"

    Then in each worker:

    - the sockets to Redis or memcached are the same ones as in the other workers, so one worker may read the answer to
      another's command: a cached call returns the result of another call, with no error;
    - the threads that refresh results in the background, or that receive the messages of a near cache, are gone;
    - a lock one of those threads held stays held.

## Where it happens

| Server | The process that forks runs | Safe |
| --- | --- | --- |
| uvicorn, hypercorn, gunicorn with an ASGI worker | the lifespan in each worker, after the fork | yes: open the cache in the lifespan |
| gunicorn without `--preload` | nothing of your application: each worker imports it | yes |
| gunicorn with `--preload`, uWSGI without `lazy-apps` | the import of your application, once, before the fork | yes, if nothing calls the cache as the application is imported, such as a warm-up |
| Celery with the prefork pool | the import of your tasks, before the fork | yes, if nothing calls the cache as the tasks are imported |
| `multiprocessing` with the `fork` start method | whatever ran before `Process.start()` | yes, if the parent didn't call the cache; the default start method is no fork since Python 3.14 |

## Open in each worker

To connect as each worker starts, and to see a server that is down then and not at the first request, open the cache in
code that runs in the worker:

=== "ASGI: the lifespan"

    ```python
    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        async with cache:  # runs in each worker, after the fork
            yield
    ```

=== "gunicorn: post_fork"

    ```python
    # gunicorn.conf.py
    def post_fork(server, worker):
        from app.caching import cache

        cache.open()  # runs in each worker, right after the fork


    def worker_exit(server, worker):
        from app.caching import cache

        cache.close()
    ```

=== "Celery: worker_process_init"

    ```python
    from celery.signals import worker_process_init, worker_process_shutdown

    from app.caching import cache


    @worker_process_init.connect
    def open_cache(**_kwargs: object) -> None:
        cache.open()  # runs in each process of the pool, after the fork


    @worker_process_shutdown.connect
    def close_cache(**_kwargs: object) -> None:
        cache.close()
    ```

??? info "Why pashe detects no fork"

    pashe doesn't watch for a fork, as most libraries of connections don't, such as
    [SQLAlchemy](https://docs.sqlalchemy.org/core/pooling.html#using-connection-pools-with-multiprocessing-or-os-fork),
    [psycopg](https://www.psycopg.org/psycopg3/docs/advanced/async.html), httpx, aiohttp and asyncpg: they connect
    lazily, and ask to connect after the fork. A library that resets only some of what it holds gives a false sense of
    safety: a worker then shares the rest, as one HTTP client of the
    [AssemblyAI SDK](https://github.com/AssemblyAI/assemblyai-python-sdk/issues/340) did. The servers say the same: open
    connections in `post_fork`, or let each worker load the application, as
    [Heroku](https://devcenter.heroku.com/articles/forked-pg-connections) and
    [Pyramid](https://docs.pylonsproject.org/projects/pyramid_cookbook/en/latest/deployment/forked_threaded_servers.html)
    advise.

    redis-py drops the connections of its parent in a worker by itself, in its sync client; GLIDE refuses a client its
    parent made with `ClosingError`. memcached, SQLite and the threads of pashe rely on the rule above.
