# 0006. Offline speedups that are unsafe or worth too little

Status: Rejected · 2026-12-21

## Context
A plan to speed up `manage.py compress` was checked against the code. In a synthetic run (1,301
templates, 300 small JS files, no external commands, Python 3.14, Django 5.1), parsing templates took
0.63 s of 0.79 s, and reading source files about 0.01 s. A project with slow precompilers or remote
storage will look different.

## Decision
Don't do these:

- **Cache every precompiler's output by default.** The cache key is the command and the file's
  content. A changed Sass partial changes neither, so the old output would be served. Adding the
  file's mtime doesn't help, because the partial is a different file.
  `DJ_ASSETS["CACHEABLE_PRECOMPILERS"]` stays opt-in.
- **Cache compress nodes between contexts or runs.** `{% extends %}` can depend on the context, so the
  nodes can differ for each one. Templates are already parsed only once per run.
  Reusing them only for templates without `{% extends %}` is safe, but gained 2.5%
  ([0007](0007-next-offline-speedups.md)).
- **Check the manifest key before rendering the block's content.** The key is a hash of that content.
- **Cache parsed HTML by content.** Duplicate blocks are skipped before they are parsed.

Don't do these unless a profile of a real project shows they matter:

- **Read source files in parallel.** Reading was about 1% of the synthetic run.
- **Write to local storage, then sync to the real one.** It changes the storage contract and how
  projects deploy, and only helps with slow remote storage.
