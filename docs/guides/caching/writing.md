# Writing and dropping a result

Your data changed, and the cache still holds the old result. You can write the new one, load it
now, remove it, or declare it old. These are different things, so here they are side by side.

## Choosing

!!! tip "Not sure? Invalidate by tag"

    One write often makes several results wrong: the user, the list of users, the page of a team. A
    tag finds them all, and `delete` has to name each one.

### Functions

| What happened | Call | The entry in the backend | The next call gets |
| --- | --- | --- | --- |
| you know the new result | `get_user.set(user, 1)` | replaced | the new result |
| you want it loaded now | `get_user.refresh(1)` | replaced | the new result |
| one result is wrong | `get_user.delete(1)` | **removed** | a load |
| a group of results is wrong | [`cache.invalidate_tags("users")`](../invalidation/tags.md) | **stays**, and answers no more | a load |
| a function that writes makes them wrong | [`@cache.invalidates(tags=["users"])`](../invalidation/writes.md) | stays, and answers no more | a load |
| every result of a function is wrong | [`get_user.invalidate_all()`](../invalidation/all.md) | stays, and answers no more | a load |
| everything in the cache is wrong | [`cache.invalidate_all()`](../invalidation/all.md) | stays, and answers no more | a load |
| you need the space back | [`cache.delete_all()`](../invalidation/all.md#delete-all) | **every one removed** | a load |

### Batches

A [batch](batches.md) has `set`, `refresh` and `delete` too, and they take what its call takes, items:

| What happened | Call | The entries in the backend | The next call gets |
| --- | --- | --- | --- |
| you know the new results | `get_users.set({1: user})` | replaced | the new results |
| you want them loaded now | `get_users.refresh([1, 2])` | replaced; **removed** for an item your function leaves out | the new results |
| some results are wrong | `get_users.delete([1, 2])` | **removed** | a load |

## Usage

=== "Sync"

    ```python hl_lines="17 20 22 27"
    --8<-- "caching_functions/writing_sync.py"
    ```

=== "Async"

    ```python hl_lines="17 20 22 27"
    --8<-- "caching_functions/writing_async.py"
    ```

`get`, `set`, `refresh` and `delete` take the same arguments as your function, so they find the same
entry.

## Delete or invalidate

**`delete` removes an entry. `invalidate` declares entries old.**

```mermaid
flowchart LR
    delete(["delete(1)"]) -- "removes" --> one["the entry user:1"]
    invalidate(["invalidate_tags('users')"]) -- "changes" --> version["the version of the tag users"]
    version -. "no longer matches" .-> many["every entry with the tag"]
    classDef fromCache fill:#f7b500,color:#000000,stroke:#c98f00
    class one,version,many fromCache
```

`delete` needs to know the key, and takes one call for one entry. `invalidate` needs a tag alone:
it changes one version, however many entries carry the tag. An entry stored with the old one
answers no more, and stays in the backend until its TTL ends.

## Races

A load that started before your `set` or `delete` read the old data:

1. In the same process pashe knows of your write, and that load stores nothing.
2. In another process it doesn't know, and stores the old result over yours, until its TTL ends.
3. A tag has no such gap: a load stores its result under the versions of the tags it read first, so
   one that started before `invalidate_tags` is a miss in every process.

With more than one process, invalidate after a write to the source.

## Reading

`get_user.get(1)` is not a call of the function: it reads the fresh result and loads nothing. It's
`None` when there's none, and `get_user(1)` loads then.

## Failures

When `refresh` fails, its error reaches you, and the stored result stays.

Next: [Tags](../invalidation/tags.md).
