---
{
  "date": "2026-12-01",
  "id": "test-the-checker-by-damaging-what-it-checks",
  "kind": "lesson",
  "level": "principle"
}
---
## test-the-checker-by-damaging-what-it-checks (December 1, 2026)

**Rule**: Before trusting a checker's "no differences", run it on copies damaged in every way it claims to catch. When it does report a difference, look at both readings before deciding which side is wrong.

**Why**: the independent migration comparison was written to keep the migrator honest. Run on real data, it reported 59 wrong dates, and the migrator was right: the checker misread a nested parenthesis. Run on damaged copies, it missed a lost line that another file happened to repeat. Trusted as first written, it would have raised a false alarm and passed a real loss.