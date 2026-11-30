# Invalidation

Your cached functions carry tags, as in [tags](../../../cache/invalidation/tags.md). Say the shop has a model,
a cached function that reads it, and a function that writes it.

!!! abstract "API Reference"

    [`Cache.invalidate_tags`][pashe.Cache.invalidate_tags]

```python
# shop/models.py
from django.db import models


class Product(models.Model):
    name = models.CharField(max_length=100)
    reviewed = models.BooleanField(default=False)
```

```python hl_lines="17-20"
# shop/products.py
import functools

from django.db import transaction

from shop.caching import cache
from shop.models import Product


@cache(ttl=60, key="product:{product_id}", tags=["product:{product_id}"])
def get_product_name(product_id: int) -> str:
    return Product.objects.get(pk=product_id).name


def rename(product_id: int, name: str) -> None:
    Product.objects.filter(pk=product_id).update(name=name)
    transaction.on_commit(
        functools.partial(cache.invalidate_tags, f"product:{product_id}", "products"),
        robust=True,  # an error of the backend is logged: the commit is done
    )
```

The commit isn't in `rename`: a view calls it inside its transaction, with other writes, and
commits at its end, as every view does with `ATOMIC_REQUESTS`:

```python hl_lines="9"
# shop/views.py
from django.db import transaction
from django.http import HttpRequest, HttpResponse

from shop.models import Product
from shop.products import rename


@transaction.atomic  # commits at the end of the view, not in rename
def rename_product(request: HttpRequest, product_id: int) -> HttpResponse:
    rename(product_id, request.POST["name"])
    Product.objects.filter(pk=product_id).update(reviewed=False)
    return HttpResponse(status=204)
```

## `on_commit`

`rename` can't invalidate when it returns: a read between the invalidation and the commit
would load the old name and store it again, for its whole TTL. `transaction.on_commit` of Django
runs the invalidation once the view commits, and `get_product_name(1)` refreshes then. Django runs it:

- inside `transaction.atomic()`, after the outermost block commits, so no call loads the old row
  between the invalidation and the commit;
- after a rollback, never, and after a rollback of a savepoint, never for the writes inside it;
- with no transaction, at once.

## Bulk writes

The tags come from the function, not from the rows, so `update()`, `bulk_create()` and raw SQL
invalidate too. With `robust=True`, an error of the backend is logged by Django: the commit is
done, and the results stay until their TTL ends.

## Async views

An async view runs the write in a thread, as Django runs transactions in sync code:
`await sync_to_async(rename)(1, "Kettle")`.
