# Recipes

Each recipe solves one problem with a program you can copy and run.

| You want to | When |
| --- | --- |
| [Cache an API call](api-call.md) | a partner's API is slow, fails now and then, and answers the same for minutes. |
| [Build a report once](dashboard.md) | a report takes seconds to build, and everyone opens the dashboard at the same time. |
| [Show a change at once](show-changes.md) | you change a price, and the product page and every list of its category must show it. |
| [Load many items](many-items.md) | a page shows fifty prices, and fifty cached calls would be fifty round trips. |
| [Keep an access token](access-token.md) | a provider hands out tokens, and tells how long each one is valid. |
| [Cache data of one user](per-user.md) | orders of a customer are cached, and nobody should read an email in your Redis. |
| [Warm up after a deploy](warm-up.md) | the first visitors after a deploy find an empty cache, and wait. |
| [Survive a Redis outage](outage.md) | Redis goes down, and your service must neither stop nor flood the database. |
| [Invalidate after a commit](after-commit.md) | one function writes, and another commits: a dependency that opens the session for every route. |
| [Run a job once](cron-job.md) | every process starts the nightly job, and only one should run it. |
| [Limit logins](login-limit.md) | someone guesses passwords, and you want to stop them after three attempts. |
| [Serve cached pages](web-service.md) | an endpoint answers from the cache, and browsers should know how long the page is fresh. |
| [Keep hot keys in memory](near-cache.md) | a few keys get most of the reads, and each read is a round trip to Redis. |
