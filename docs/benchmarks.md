# Benchmarks

These numbers compare dj-cinch with django-compressor 4.7.0 on six open-source projects. On their pages,
the `{% compress %}` tags render 2.5 to 14 times faster. `manage.py compress` is 1.4 times faster for two
projects, and about equal for the other three that use it.

| Project | Version | Uses |
|---|---|---|
| [Healthchecks](https://github.com/healthchecks/healthchecks) | [54c16e9](https://github.com/healthchecks/healthchecks/tree/54c16e9243a4e43a695ca24b1d547f266aa7fe17) | 27 blocks, no precompilers |
| [pretix](https://github.com/pretix/pretix) | [8dcb625](https://github.com/pretix/pretix/tree/8dcb625506a15b14844488c6c48b9198f7b8dfb3) | 31 blocks, Sass |
| [eventyay](https://github.com/fossasia/eventyay) | [931f4ad](https://github.com/fossasia/eventyay/tree/931f4adfbafcd33732b439f5049389432a207ed6) | 108 blocks, Sass and esbuild |
| [byro](https://github.com/byro/byro) | [79565f6](https://github.com/byro/byro/tree/79565f6654c4e601a024b0abf2559ff5eb39a775) | 5 blocks, Sass |
| [helfertool](https://github.com/helfertool/helfertool) | [cb7a2c3](https://github.com/helfertool/helfertool/tree/cb7a2c3ffab1f7c0252c254adc4a2aa9aa2c0b83) | 4 blocks, Sass |
| [ephios](https://github.com/ephios-dev/ephios) | [a9e5ddc](https://github.com/ephios-dev/ephios/tree/a9e5ddcd9666e700bf5b1f8da8286eb5acea478d) | 3 blocks, Sass, compressed on request |

pretix and eventyay were also used to make dj-cinch faster. The other four weren't.

The tables have the median of 7 runs, and the fastest and slowest run in brackets. "About equal" means that
those ranges overlap. dj-cinch was at
[448b136](https://github.com/adamghill/dj-cinch/commit/448b136addbdd6bb1a1a84c08e46d052d7efd718), on a
cloud machine with 4 CPUs, on 2026-12-24.

All projects were also measured at
[a8fc44a](https://github.com/adamghill/dj-cinch/commit/a8fc44a3a0d3fd6fb4d79cdc69c7ccbc9d69f8a8), on an Apple M1
Pro with 10 cores that was also doing other work. The tags rendered 2.5 times (ephios) to 17 times
(Healthchecks) faster there. byro differed most from the table below: 2.7 times instead of 4.6.

## Rendering a page

The time for all `{% compress %}` tags of one page, after its files were compressed:

| Project | django-compressor | dj-cinch | |
|---|---|---|---|
| Healthchecks | 497 µs (491-950) | 35 µs (34-53) | 14.2 times faster |
| byro | 208 µs (198-209) | 45 µs (43-48) | 4.6 times faster |
| helfertool | 116 µs (111-125) | 25 µs (24-26) | 4.7 times faster |
| pretix | 51 µs (50-56) | 20 µs (18-23) | 2.5 times faster |
| ephios | 1521 µs (1445-1765) | 538 µs (520-555) | 2.8 times faster |

The tags are often a small part of a page, so a whole request gains less:

| Project | django-compressor | dj-cinch | |
|---|---|---|---|
| Healthchecks | 1.49 ms (1.44-2.87) | 0.98 ms (0.94-1.31) | 1.5 times faster |
| ephios | 10.41 ms (9.32-10.81) | 9.05 ms (8.71-9.33) | about equal |
| helfertool | 1.63 ms (1.56-1.68) | 1.48 ms (1.46-1.52) | 1.1 times faster |
| byro | 15.21 ms (14.31-16.07) | 15.28 ms (14.81-16.15) | about equal |
| pretix | 2.72 ms (2.63-2.81) | 2.77 ms (2.64-2.93) | about equal |

These are the login pages, and the home page of helfertool. The pages of eventyay need PostgreSQL, so they
weren't measured.

## Building with `manage.py compress`

| Project | django-compressor | dj-cinch | |
|---|---|---|---|
| eventyay | 8.53 s (7.97-8.66) | 5.94 s (5.69-6.02) | 1.4 times faster |
| Healthchecks | 0.33 s (0.29-0.39) | 0.24 s (0.23-0.27) | 1.4 times faster |
| pretix | 2.22 s (2.17-2.31) | 2.15 s (2.04-2.38) | about equal |
| byro | 0.46 s (0.42-0.66) | 0.43 s (0.40-0.49) | about equal |
| helfertool | 0.70 s (0.67-0.81) | 0.66 s (0.64-0.71) | about equal |

Don't expect builds to be twice as fast:

- `benchmarks/compare.py` does show that (0.41 s and 0.90 s, with `collectstatic`), but for a generated site
  with 100 small pages. None of these projects gains that much on 4 CPUs.
- The result probably depends on the number of CPUs, because dj-cinch runs commands such as esbuild at the
  same time. With 10 cores, on another machine, eventyay was 2.0 times faster (3.4 s and 6.9 s).
- `--processes` isn't always faster. With 4 processes eventyay took 8.82 s, because each process runs esbuild
  for the files they share.

## Method

- Both libraries run in the same environment, with the project's own `COMPRESS_*` settings. For dj-cinch
  they are copied to `DJ_CINCH`.
- Both use SQLite, a local-memory cache and `DEBUG = False`. Both minify CSS with rcssmin, also for byro and
  helfertool, which use csscompressor themselves.
- Each run is a new process. One more run comes first and doesn't count, because it reads from a cold disk.
  Runs are never parallel, and the libraries take turns to go first.
- A page is requested with Django's test client, so there is no web server or network. A run takes the
  median of 150 requests.
- Both libraries have to write the same CSS and JavaScript, or the benchmark fails. The `?hash` in image URLs
  is ignored, because it depends on the time of the file.

## Run it yourself

```bash
uv run python benchmarks/real_sites.py --runs 7
```

The first run downloads about 2 GB, and it runs the code of the projects. It needs
[uv](https://docs.astral.sh/uv/), Node for eventyay, gettext, and the headers of OpenLDAP and SASL for
helfertool. Use `--only healthchecks` for a quick start.
