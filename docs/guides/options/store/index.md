# Store

By default, pashe stores every result. [`Store`][pashe.options.Store], from `pashe.options`, keeps
out the results that aren't worth keeping: one that [will change soon](when.md),
or one the source [returns fast anyway](slower-than.md).

!!! abstract "API Reference"

    [`Store`][pashe.options.Store]

## Which rule to take

- [`when`](when.md): what the result says.
- [`slower_than`](slower-than.md): how long its load took.
- [`max_bytes`](max-bytes.md): how large it is.

## Results left out

The call still returns a result that's left out, and reports `MISS`.

### Writes by hand

The rule holds however a result gets in:

1. If `when` refuses a result from `get_order.set(order, 1)` or `refresh`, the stored one is dropped
   rather than kept, and so is one over `max_bytes`.
2. `set` loads nothing, so `slower_than` doesn't apply to it.

### Items of a batch

In a batch, `when` and `max_bytes` are checked for each item,
and `slower_than` against the load of the whole batch.
