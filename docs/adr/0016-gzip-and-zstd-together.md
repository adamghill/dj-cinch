# 0016. Write gzip and zstd copies together

Status: Proposed · 2026-12-24

## Context
`GzipCompressorFileStorage` writes a `.gz` copy and `ZstdCompressorFileStorage` a `.zst` copy, and a project
has to choose one. With only zstd, browsers without it get no precompressed file: Safari supports it
[from 26.3](https://webkit.org/blog/17798/webkit-features-for-safari-26-3/), and not on older versions of
macOS.

The zstd copies are also larger than they should be. Django's admin JavaScript, joined together:

| | Bytes |
|---|---|
| Not compressed | 93,770 |
| zstd, default level (now) | 20,741 |
| gzip, level 9 (now) | 18,660 |
| zstd, level 19 | 17,427 |

## Decision
- Add a storage that writes both copies, `GzipZstdCompressorFileStorage`. The existing two stay.
- All three share one base class with a list of suffixes and functions, so a project can add its own.
- Compress zstd at level 19. A file is compressed once and downloaded many times.
- As now, the copies are written before the file itself, so a file that exists always has its copies.

## Alternatives
- **A `PRECOMPRESS` setting** instead of classes. It wouldn't work with a storage from `STORAGES` that isn't
  ours, and it is a second way to say the same.
- **Leave it to the server.** Fine for many projects, but a server that compresses on each request uses a
  low level.
- **Use `backports.zstd` on Python 3.11 to 3.13.** It is a dependency, for versions that will go away.
- **Add Brotli too.** Rejected in [0017](0017-no-brotli.md).

## Consequences
- The new class needs Python 3.14, like the zstd one.
- Files that already exist keep their larger zstd copy until their content changes or `CACHE/` is deleted.
- Level 19 is slower. Time it with `benchmarks/real_sites.py` before it is accepted.
