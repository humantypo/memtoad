# Lessons Learned

Anti-patterns for the fixture project.

---

## check-before-the-call (November 19, 2026)

**Rule**: Run a guard before the call it guards.

**Why**: the guard ran after the side effect had happened.

---

## old-install-script-lesson (June 2026; retired Nov 2026: the install scripts were removed)

**Rule**: The install script is the last place to enforce setup.

---
A loose line between entries, after a separator.
