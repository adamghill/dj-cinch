# Benchmarks

These numbers compare dj-cinch with django-compressor 4.7.0 on six open-source projects. On their pages,
the `{% compress %}` tags render 3 to 14 times faster. `manage.py compress` is 1.4 times faster for two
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
[9dd2e99](https://github.com/adamghill/dj-cinch/commit/9dd2e99d2e2d17bbaf0532b6a67f701033997427), on a
cloud machine with 4 CPUs, on 2026-12-24.

All projects were measured again at
[a8fc44a](https://github.com/adamghill/dj-cinch/commit/a8fc44a3a0d3fd6fb4d79cdc69c7ccbc9d69f8a8), on an Apple M1
Pro with 10 cores that was also doing other work. The tags rendered 2.5 times (ephios) to 17 times
(Healthchecks) faster there. byro differed most from the table below: 2.7 times instead of 5.6. The code before
and after those changes was equally fast for byro and Healthchecks on that machine.

## Rendering a page

The time for all `{% compress %}` tags of one page, after its files were compressed:

| Project | django-compressor | dj-cinch | |
|---|---|---|---|
| Healthchecks | 448 µs (441-472) | 32 µs (32-33) | 14.0 times faster |
| byro | 171 µs (165-197) | 31 µs (29-32) | 5.6 times faster |
| helfertool | 108 µs (106-114) | 24 µs (23-24) | 4.5 times faster |
| pretix | 49 µs (43-50) | 15 µs (14-16) | 3.2 times faster |
| ephios | 1183 µs (1153-1242) | 431 µs (419-446) | 2.7 times faster |

The tags are often a small part of a page, so a whole request gains less:

| Project | django-compressor | dj-cinch | |
|---|---|---|---|
| Healthchecks | 1.30 ms (1.28-1.35) | 0.87 ms (0.84-0.89) | 1.5 times faster |
| ephios | 7.87 ms (7.72-8.29) | 7.04 ms (6.72-7.29) | 1.1 times faster |
| helfertool | 1.49 ms (1.43-1.61) | 1.40 ms (1.36-1.42) | 1.1 times faster |
| byro | 11.66 ms (11.30-12.03) | 11.49 ms (10.80-11.93) | about equal |
| pretix | 2.47 ms (2.21-2.56) | 2.41 ms (2.23-2.96) | about equal |

These are the login pages, and the home page of helfertool. The pages of eventyay need PostgreSQL, so they
weren't measured.

## Building with `manage.py compress`

| Project | django-compressor | dj-cinch | |
|---|---|---|---|
| eventyay | 7.49 s (7.16-8.02) | 5.21 s (5.03-5.56) | 1.4 times faster |
| Healthchecks | 0.30 s (0.26-0.33) | 0.21 s (0.21-0.23) | 1.4 times faster |
| pretix | 1.92 s (1.75-2.07) | 1.80 s (1.66-1.92) | about equal |
| byro | 0.37 s (0.35-0.37) | 0.34 s (0.33-0.41) | about equal |
| helfertool | 0.59 s (0.58-0.68) | 0.57 s (0.54-0.59) | about equal |

Don't expect builds to be twice as fast:

- `benchmarks/compare.py` does show that (0.36 s and 0.71 s, with `collectstatic`), but for a generated site
  with 100 small pages. None of these projects gains that much on 4 CPUs.
- The result probably depends on the number of CPUs, because dj-cinch runs commands such as esbuild at the
  same time. With 10 cores, on another machine, eventyay was 2.0 times faster (3.4 s and 6.9 s).
- `--processes` isn't always faster. With 4 processes eventyay took 7.75 s, because each process runs esbuild
  for the files they share.

## Method

- Both libraries run in the same environment, with the project's own `COMPRESS_*` settings. For dj-cinch
  they are copied to `DJ_CINCH`.
- Both use SQLite, a local-memory cache and `DEBUG = False`. Both minify CSS with rcssmin, also for byro and
  helfertool, which use csscompressor themselves.
- Each run is a new process. Runs are never parallel, and the libraries take turns to go first.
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
