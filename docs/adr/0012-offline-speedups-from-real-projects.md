# 0012. Offline speedups measured on real projects

Status: Proposed · 2026-12-24

## Context
The generated projects in `benchmarks/offline.py` said that dj-assets was twice as fast as
django-compressor. On pretix (467 templates) it was 6% slower, and on eventyay (724 templates, 108
blocks) equally fast. A trace of eventyay showed why:

- 52 runs of esbuild compiled 23 different files. Blocks share files, but each block compiled its own.
- The files of one block were compiled one after another, however many workers were free.
- No block was compressed until every template was parsed.

`benchmarks/real_sites.py` times both projects, without their start (10 cores, medians):

| Project | django-compressor | Before | Now | Now, 4 processes |
|---|---|---|---|---|
| pretix | 1.07 s | 1.14 s | 1.00 s | 0.59 s |
| eventyay | 9.2 s | 9.2 s | 3.5 s | 8.2 s |

## Decision
1. **A worker that waits doesn't count.** At most 4 blocks run Python code, but a block that waits for a
   command or remote storage makes place for another, up to the number of CPUs. An explicit
   `OFFLINE_WORKERS` is still an exact limit.
2. **A command runs once per file and build.** The key is the command, the file and its content. All
   commands of a block start together, and they start while other templates are still being parsed.
3. **A block that templates inherit is rendered once** if its content is constant
   ([0011](0011-render-constant-blocks-once.md)), and only nodes that a child changes are copied.
4. **`--processes` divides the templates over processes.** The default stays 1.

## Alternatives
- **Use processes by default.** Each process runs the commands of shared files again, which made
  eventyay more than twice as slow. It also needs `fork`.
- **Take back a worker's place when its command is done, and wait if there is none.** It is a deadlock
  if the worker holds a lock that the others need. So the limit can be exceeded for a moment.
- **Always compress while parsing.** Without commands the threads only compete for the GIL: 300 pages with
  a shared parent took 8% longer.
- **Skip files that already exist.** 1,000 blocks took 21% less time, but only if the output of the last
  build is still there. It adds a call per file to remote storage.
- **Get the mtimes of images from the disk instead of the cache.** 3%, which is within the noise.
- **Check the template files that were found, without asking the loaders.** 2%. Reading them takes the time.

## Consequences
- A Sass partial that changes during a build can be missed by a later block. Duplicate blocks already
  worked that way. Nothing is kept for the next build ([0006](0006-rejected-offline-speedups.md)).
- A filter or backend that starts its own command has to use `dj_assets.offline.workers.waiting()` to
  gain from the first change, and it isn't covered by the second.
- Judge a change to `compress` with `benchmarks/real_sites.py` too. The generated projects missed all of this.
- On free-threaded Python 3.14, 1,000 local blocks took 0.23 s with 10 workers and 0.75 s with 1, so the
  limit of 4 should be looked at again when projects use it.
