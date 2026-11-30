# Architectural Decisions

Design principles for the fixture project. Synthetic text, written for the migration tests.

Last full review: November 20, 2026

---

### a-deeper-heading-before-any-entry

Text under a heading that isn't an entry: 2.0 never archived it, so 3.0 must carry it.

## retries-use-backoff (November 18, 2026)

Retries use exponential backoff with jitter, capped at five attempts.

### Why

A fixed interval caused a thundering herd during the October outage.

```
## not-a-heading-inside-a-fence
```

---

## retries-are-fixed-interval (June 2026; superseded by retries-use-backoff)

Retries waited a fixed two seconds.

---

# 2026 divider

## committer-style-heading (August 2026, supersedes some-older-rule)

A heading that mentions superseding without 2.0's label grammar stays in force.

---

## cache-is-per-endpoint (August 2026)

Cache lifetime is set per endpoint.
An odd trailing line that belongs to the entry.
