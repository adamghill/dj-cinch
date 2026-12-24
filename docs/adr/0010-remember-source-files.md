# 0010. Remember which files a block refers to

Status: Accepted · 2026-12-23

## Context
The cache key of a block contains the modification times of its files. To find the files, every render
parsed the block's HTML and checked the disk, even when the output was in the cache. That was most of
the time a cached page took. [0007](0007-next-offline-speedups.md) left page render alone, because the
gap to django-compressor was small, but both libraries did this work.

## Decision
Each process remembers the files of a block by its content, for `DJ_ASSETS["MTIME_DELAY"]` seconds but
at most 10. A cached block of 10 files renders in 50 us instead of 199 us, and one of 1 file in 20 us
instead of 41 us.

Modification times still come from the shared cache, so a changed file is noticed as soon as before.
With `DEBUG` on, or `MTIME_DELAY` at 0, nothing is remembered.

## Alternatives
- **Remember the modification times in the process too.** It saves the second call to the cache, but
  `manage.py mtime_cache --clean` couldn't clear them.
- **Use `MTIME_DELAY` without a limit.** Projects that clear the mtimes when they deploy can set it to
  days, and then a file that moves would be missed for days.

## Consequences
- A file that moves, for example from an app's folder to `STATIC_ROOT`, is noticed up to 10 seconds
  later. A file that is gone is looked up again right away, once its modification time expires.
- 1,024 blocks are remembered at most. A block with different content on every page never gains.
