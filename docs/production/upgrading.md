# Upgrading

pashe is in `0.x`: a minor release, such as `0.2`, may change the API, and the [changelog](../deep-dive/changelog.md)
says how. A patch release, such as `0.1.1`, never does. From `1.0` on, only a major release breaks the API.

## What a release does to stored entries

An upgrade never makes the cache return a wrong result. At worst, entries become misses and load again:

- **The format of an entry changed.** Each entry names its format: one of another is a miss, not an error.
- **You changed a codec, a compressor or a cipher.** What the new one can't read is a miss.
- **A return type changed.** pashe stores a fingerprint of the type with each result, so an entry of the old shape is a
  miss after your deploy.

The keys of locks, rate limits and tags keep their names in every release.

## A rolling deploy

During a rolling deploy, old and new processes share a backend. Each reads what it can, and takes the rest as a miss. A
lock or a rate limit holds across both versions.

## Before you upgrade

1. Read the changelog of every release between yours and the new one.
2. Run your tests: a removed option fails at import, not in production.
3. Expect a short rise of misses if the entry format changed, and with it of loads of your source.
