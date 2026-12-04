# Getting help

## A question

Look at [Troubleshooting](../production/troubleshooting.md) and the [FAQ](../production/faq.md) first. Not there? Open
an [issue](https://github.com/eugeneliukindev/pashe/issues) and ask.

## A bug

Open an [issue](https://github.com/eugeneliukindev/pashe/issues), with:

- the versions of pashe, Python, and your server, such as Redis 8 or Postgres 17;
- the smallest code that shows it, over a `MemoryBackend` when the bug isn't of a server;
- what a [`LoggingHook`](../concepts/hooks/logging.md) logged, and the traceback.

## A security issue

!!! warning "Don't open a public issue"

    Report it privately, as [Reporting a vulnerability](security.md#reporting-a-vulnerability) tells.
