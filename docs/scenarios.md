(scenarios)=

# Common Deployment Scenarios

This document presents the most typical scenarios in which dj-cinch
can be configured, and should help you decide which method you may want to
use for your stack.

## In-Request Compression

This is the default method of compression. Where-in dj-cinch will
go through the steps outlined in {ref}`behind_the_scenes`. You will find
in-request compression beneficial if:

- Using a single server setup, where the application and static files are on
  the same machine.
- Prefer a simple configuration. By default, there is no configuration
  required.

## Caveats

- If deploying to a multi-server setup and using
  {attr}`~django.conf.settings.DJ_CINCH["PRECOMPILERS"]`, each binary is
  required to be installed on each application server.
- Application servers may not have permissions to write to your static
  directories. For example, if deploying to a CDN (e.g. Amazon S3)
- The cached output links to a file. If the cache outlives the files, pages link
  to files that don't exist until the cache entry expires. For example, containers
  that start with an empty disk but share a Redis cache. Use offline compression,
  keep the files on shared storage, or clear the cache when you deploy.

## Offline Compression

This method decouples the compression outside of the request
(see {ref}`behind_the_scenes`) and can prove beneficial in the speed,
and in many scenarios, the maintainability of your deployment.
You will find offline compression beneficial if:

- Using a multi-server setup. A common scenario for this may be multiple
  application servers and a single static file server (CDN included).
  With offline compression, you typically run `manage.py compress`
  on a single utility server, meaning you only maintain
  {attr}`~django.conf.settings.DJ_CINCH["PRECOMPILERS"]` binaries in one
  location.
- You store compressed files on a CDN.
- You want the best possible performance.

## Caveats

- If your templates have complex logic in how template inheritance is done
  (e.g. `{% extends context_variable %}`), then this becomes a problem,
  as offline compression will not have the context, unless you set it in
  {attr}`~django.conf.settings.DJ_CINCH["OFFLINE_CONTEXT"]`
- Due to the way the manifest file is used, while deploying across a
  multi-server setup, your application may use old templates with a new
  manifest, possibly rendering your pages incoherent. The current suggested
  solution for this is to change the
  {attr}`~django.conf.settings.DJ_CINCH["OFFLINE_MANIFEST"]` path for each new
  version of your code. This will ensure that the old code uses old
  compressed output, and the new one appropriately as well.

(whitenoise)=

## WhiteNoise

[WhiteNoise](https://whitenoise.readthedocs.io) lets browsers keep a file forever if its name has a hash
that it recognizes. By itself it only knows the files in the manifest of Django's
`ManifestStaticFilesStorage`, so browsers would keep dj-cinch's files for 60 seconds.

**dj-cinch changes a setting of WhiteNoise for this.** When Django starts, it does the same as:

```python
WHITENOISE_IMMUTABLE_FILE_TEST = r"[./][0-9a-f]{12}\.\w+$"
```

It only does so if `whitenoise.middleware.WhiteNoiseMiddleware` is in `MIDDLEWARE` and your settings don't
have a `WHITENOISE_IMMUTABLE_FILE_TEST`. {attr}`~django.conf.settings.DJ_CINCH["WHITENOISE"]` turns it off.

The setting replaces WhiteNoise's own test, so the pattern also matches the files that Django renamed. It
matches any file with 12 hexadecimal characters before its extension. Set your own pattern if:

- something else, such as Vite, adds a different kind of hash
- you have a file with such a name whose content can change
- you use a subclass of WhiteNoise's middleware, which dj-cinch doesn't look for

Use {ref}`offline compression <offline_compression>` with WhiteNoise. It looks for files when the server
starts, so it doesn't find the ones that are made during a request.

Every setup is unique, and your scenario may differ slightly. Choose what
is the most sane to maintain for your situation.
