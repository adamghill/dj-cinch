(settings)=

# Settings

```{eval-rst}
.. currentmodule:: django.conf.settings
```

dj-cinch has a number of settings that control its behavior.
They are configured as keys in the ``DJ_CINCH`` dictionary inside your
``django.conf.settings``, and they've been given sensible defaults.

Examples such as `DJ_CINCH["OFFLINE"] = True` change a key of a dictionary that already exists, so start
with `DJ_CINCH = {}` or put the key in the dictionary:

```python
DJ_CINCH = {
    "OFFLINE": True,
}
```

## Base settings

```{eval-rst}
.. attribute:: DJ_CINCH["ENABLED"]

    :default: the opposite of ``DEBUG``

    Boolean that decides if compression will happen. To test compression
    when ``DEBUG`` is ``True`` ``DJ_CINCH["ENABLED"]`` must also be set to
    ``True``.

    When ``DJ_CINCH["ENABLED"]`` is ``False`` the input will be rendered without
    any compression except for code with a mimetype matching one listed in the
    :attr:`~django.conf.settings.DJ_CINCH["PRECOMPILERS"]` setting. These
    matching files are still passed to the precompiler before rendering.

    An example for some javascript and coffeescript.

    .. code-block:: django

        {% load compress %}

        {% compress js %}
        <script type="text/javascript" src="/static/js/site-base.js"></script>
        <script type="text/coffeescript" charset="utf-8" src="/static/js/awesome.coffee"></script>
        {% endcompress %}

    With ``DJ_CINCH["ENABLED"]`` set to ``False`` this would give you something
    like this::

        <script type="text/javascript" src="/static/js/site-base.js"></script>
        <script src="/static/CACHE/js/awesome.8dd1a2872443.js"></script>
```

```{eval-rst}
.. attribute:: DJ_CINCH["URL"]

    :Default: ``STATIC_URL``

    Controls the URL that linked files will be read from and compressed files
    will be written to.
```

```{eval-rst}
.. attribute:: DJ_CINCH["ROOT"]

    :Default: ``STATIC_ROOT``

    Controls the absolute file path that linked static will be read from and
    compressed static will be written to when using the default
    :attr:`~django.conf.settings.DJ_CINCH["STORAGE"]`
    ``dj_cinch.storage.CompressorFileStorage``.
```

```{eval-rst}
.. attribute:: DJ_CINCH["OUTPUT_DIR"]

    :Default: ``'CACHE'``

    Controls the directory inside :attr:`~django.conf.settings.DJ_CINCH["ROOT"]`
    that compressed files will be written to.
```

```{eval-rst}
.. attribute:: DJ_CINCH["SRI_HASHES"]

    :Default: ``()``

    An iterable of hash algorithm names to include as Subresource Integrity (SRI)
    values on compiled ``<script>`` and ``<link rel="stylesheet">`` tags.
    Supported values are ``"sha256"``, ``"sha384"``, and ``"sha512"``. When empty,
    SRI attributes are not added.

    Example::

        DJ_CINCH["SRI_HASHES"] = ("sha384",)

    Example with multiple hashes::

        DJ_CINCH["SRI_HASHES"] = ("sha256", "sha384", "sha512")
```

```{eval-rst}
.. attribute:: DJ_CINCH["SRI_CROSSORIGIN"]

    :Default: ``None``

    Optional ``crossorigin`` attribute value to include alongside SRI hashes.
    Common values are ``"anonymous"`` or ``"use-credentials"``. When unset, the
    attribute is omitted.
```

## Backend settings

```{eval-rst}
.. attribute:: DJ_CINCH["BACKENDS"]

    :default: ``{'css': {'BACKEND': 'dj_cinch.backends.filters.FiltersBackend', 'FILTERS': ['dj_cinch.filters.css_default.CssAbsoluteFilter']}, 'js': {'BACKEND': 'dj_cinch.backends.filters.FiltersBackend', 'FILTERS': []}}``

    A mapping of resource kinds to backend configuration dictionaries. Each
    dictionary must contain a ``BACKEND`` key with the dotted path to a class
    implementing ``dj_cinch.backends.base.BaseCompressorBackend``. Other keys
    are passed to the backend as ``options``.

    The main difference between a backend and a filter is the scope of control:

    - A **backend** owns every step for its asset kind. It is called for each
      file or inline script, with its ``filename`` and ``charset``, and then for
      the combined content. It returns one string, so it can't write companion
      files such as source maps.
    - A **filter** operates inside ``FiltersBackend`` on a single
      already-collected content string. Filters are useful for content-only
      transforms such as URL rewriting or minification.

    Built-in backends:

    - ``dj_cinch.backends.default.SimpleCompressorBackend`` -- returns the
      content unchanged.
    - ``dj_cinch.backends.filters.FiltersBackend`` -- applies a list of
      filter classes (the legacy filter API) in order. Accepts ``FILTERS`` with
      the list of filter classes to apply.

    Bundling JSX/React with ``esbuild`` doesn't need a custom backend, see
    :ref:`reactjs-support`.
```



### Built-in filters

The following filter classes remain available and can be referenced from
a `FiltersBackend` configuration:

- `dj_cinch.filters.css_default.CssAbsoluteFilter` -- normalizes URLs in
  CSS `url()` statements and appends a cache-busting hash.
- `dj_cinch.filters.css_default.CssRelativeFilter` -- same as above, but
  uses relative paths instead of `DJ_CINCH["URL"]`.
- `dj_cinch.filters.minify.CssFilter` -- minifies CSS output (requires the
  `minify` extra).
- `dj_cinch.filters.minify.JsFilter` -- minifies JavaScript output (requires the
  `minify` extra).

Custom filters can be written by subclassing `dj_cinch.filters.FilterBase`,
`dj_cinch.filters.CommandInputFilter` (for precompilers), or
`dj_cinch.filters.CommandOutputFilter` (for final-output command tools) and
implementing `input` and/or `output` methods. `CommandInputFilter` was
formerly named `CompilerFilter`.

```{eval-rst}
.. attribute:: DJ_CINCH["CSS_HASHING_METHOD"]

    :Default: ``'mtime'``

    How the CSS URL filters make the hash that they add to local ``url()`` files,
    so a browser notices a changed image: ``'mtime'`` uses the modification time
    and ``'content'`` the content of the file. ``None`` adds nothing.
```

```{eval-rst}
.. attribute:: DJ_CINCH["PRECOMPILERS"]

    :Default: ``()``

    An iterable of two-tuples whose first item is the mimetype of the files or
    hunks you want to compile with the command or filter specified as the second
    item:

    #. mimetype
        The mimetype of the file or inline code that should be compiled.

    #. command_or_filter
        The command to call on each of the files. ``{infile}`` is replaced with
        the path of the file, or of a temporary file for inline code, and
        ``{outfile}`` with the path of a temporary file for the result. Without
        them, dj-cinch uses ``stdin`` and ``stdout``.

        The command doesn't run in a shell. Each placeholder has to be an
        argument of its own, and ``<``, ``>`` and ``|`` don't work.

        Alternatively, you may provide the fully qualified class name of a
        filter you wish to use as a precompiler.

    Example::

        DJ_CINCH["PRECOMPILERS"] = (
            ('text/coffeescript', 'coffee --compile --stdio'),
            ('text/less', 'lessc {infile} {outfile}'),
            ('text/x-sass', 'sass {infile}'),
            ('text/x-scss', 'sass {infile}'),
            ('text/stylus', 'stylus --print {infile}'),
            ('text/foobar', 'path.to.MyPrecompilerFilter'),
        )

    .. note::
        Leave ``{outfile}`` out if a command can only write to ``stdout``, or
        writes more files. For example, ``sass`` saves a source map next to its
        output file, but not if it writes to ``stdout``.

    With that setting (and `CoffeeScript <http://coffeescript.org/>`__ installed), you could add the following
    code to your templates:

    .. code-block:: django

        {% load compress %}

        {% compress js %}
        <script type="text/coffeescript" charset="utf-8" src="/static/js/awesome.coffee"></script>
        <script type="text/coffeescript" charset="utf-8">
        # Functions:
        square = (x) -> x * x
        </script>
        {% endcompress %}

    This would give you something like this::

        <script src="/static/CACHE/js/output.8dd1a2872443.js"></script>

    The same works for `less <http://lesscss.org/>`__, too:

    .. code-block:: django

        {% load compress %}

        {% compress css %}
        <link type="text/less" rel="stylesheet" href="/static/css/styles.less" charset="utf-8">
        <style type="text/less">
        @color: #4D926F;

        #header {
          color: @color;
        }
        </style>
        {% endcompress %}

    Which would be rendered something like::

        <link rel="stylesheet" href="/static/CACHE/css/output.8ccf8d877f18.css" type="text/css">

    .. _less: http://lesscss.org/
    .. _CoffeeScript: http://coffeescript.org/
```

```{eval-rst}
.. attribute:: DJ_CINCH["STORAGE"]

    :Default: ``'dj_cinch.storage.CompressorFileStorage'``

    The dotted path to a Django Storage backend to be used to save the
    compressed files.

    dj-cinch ships with some additional storage backends:

    * ``'dj_cinch.storage.GzipCompressorFileStorage'``

      A subclass of the default storage backend, which will additionally
      create ``*.gz`` files of each of the compressed files.

    * ``'dj_cinch.storage.ZstdCompressorFileStorage'``

      A subclass of the default storage backend, which will additionally
      create ``*.zst`` files of each of the compressed files using zstandard
      compression. Requires Python 3.14+ (uses the stdlib ``compression.zstd``
      module).
```

```{eval-rst}
.. attribute:: DJ_CINCH["STORAGE_ALIAS"]

    :Default: ``'dj_cinch'``

    The alias into Django's ``STORAGES`` setting that will be used to save
    compressed files.

    If ``STORAGES`` has this alias, dj-cinch uses that storage. Otherwise it
    uses the one in ``DJ_CINCH["STORAGE"]``.
```

## Caching settings

```{eval-rst}
.. attribute:: DJ_CINCH["CACHE_BACKEND"]

    :Default: ``"default"``

    The cache to use by dj-cinch. Must be a cache alias specified in
    your ``CACHES`` setting.
```

```{eval-rst}
.. attribute:: DJ_CINCH["REBUILD_TIMEOUT"]

    :Default: ``2592000`` (30 days in seconds)

    The period of time after which the compressed files are rebuilt even if
    no file changes are detected.
```

```{eval-rst}
.. attribute:: DJ_CINCH["MINT_DELAY"]

    :Default: ``30`` (seconds)

    The upper bound on how long any compression should take to run. Prevents
    dog piling, should be a lot smaller than
    :attr:`~django.conf.settings.DJ_CINCH["REBUILD_TIMEOUT"]`.
```

```{eval-rst}
.. attribute:: DJ_CINCH["MTIME_DELAY"]

    :Default: ``10``

    The amount of time (in seconds) to cache the modification timestamp of a
    file. Should be smaller than
    :attr:`~django.conf.settings.DJ_CINCH["REBUILD_TIMEOUT"]` and
    :attr:`~django.conf.settings.DJ_CINCH["MINT_DELAY"]`.

    Unless ``DEBUG`` is on, each process also remembers which files a block
    refers to for this long, but at most 10 seconds. ``0`` turns that off.
```

```{eval-rst}
.. attribute:: DJ_CINCH["COMMAND_TIMEOUT"]

    :Default: ``60``

    The number of seconds a precompiler or command filter may take. A command that
    takes longer is stopped and raises an error, so it can't block a web worker
    forever. ``None`` waits without a limit.
```

```{eval-rst}
.. attribute:: DJ_CINCH["CACHEABLE_PRECOMPILERS"]

    :Default: ``()``

    An iterable of precompiler mimetypes as defined in :attr:`~django.conf.settings.DJ_CINCH["PRECOMPILERS"]`
    for which the compiler output can be cached based solely on the contents
    of the input file. This lets dj-cinch avoid recompiling unchanged
    files. Caching is appropriate for compilers such as CoffeeScript where files
    are compiled one-to-one, but not for compilers such as SASS that have an
    ``import`` mechanism for including one file from another. If caching is enabled
    for such a compiler, dj-cinch will not know to recompile files when a file
    they import is modified.
```

```{eval-rst}
.. attribute:: DJ_CINCH["DEBUG_TOGGLE"]

    :Default: None

    The name of the GET variable that toggles the debug mode and prevents
    dj-cinch from performing the actual compression. Only useful for debugging.

    .. warning::

        Don't use this option in production!

        An easy convention is to only set it depending on the ``DEBUG`` setting::

            if DEBUG:
                DJ_CINCH["DEBUG_TOGGLE"] = 'whatever'

    .. note::

        This only works for pages that are rendered using the
        `RequestContext <http://docs.djangoproject.com/en/dev/ref/templates/api/#django.template.RequestContext>`__
        and the ``django.template.context_processors.request`` context processor.
```

```{eval-rst}
.. attribute:: DJ_CINCH["CACHE_KEY_FUNCTION"]

    :Default: ``'dj_cinch.cache.simple_cachekey'``

    The function to use when generating the cache key. The function must take
    one argument which is the partial key based on the source's hex digest.
    It must return the full key as a string.
```

## Offline settings

```{eval-rst}
.. attribute:: DJ_CINCH["OFFLINE"]

    :Default: ``False``

    Boolean that decides if compression should be done outside of the
    request/response loop. See :ref:`offline_compression` for details.
```



```{eval-rst}
.. attribute:: DJ_CINCH["OFFLINE_CONTEXT"]

    :Default: ``{'STATIC_URL': settings.STATIC_URL}``

    The context to be used by the ``compress`` management command when rendering
    the contents of ``{% compress %}`` template tags and saving the result in the
    offline cache.

    If you set it and your blocks use ``{{ STATIC_URL }}``, add ``STATIC_URL`` too.
    ``{% static %}`` doesn't need it.

    .. note::

        It is also possible to perform offline compression for multiple
        contexts by providing a list or tuple of dictionaries, or by providing
        a dotted string pointing to a generator function.

        This makes it easier to generate contexts dynamically for situations
        where a user might be able to select a different theme in their user
        profile, or be served different stylesheets based on other criteria.

        An example of multiple offline contexts by providing a list or tuple::

            # project/settings.py:
            DJ_CINCH["OFFLINE_CONTEXT"] = [
                {'THEME': 'plain', 'STATIC_URL': STATIC_URL},
                {'THEME': 'fancy', 'STATIC_URL': STATIC_URL},
                # ...
            ]

        An example of multiple offline contexts generated dynamically::

            # project/settings.py:
            DJ_CINCH["OFFLINE_CONTEXT"] = 'project.module.offline_context'

            # project/module.py:
            from django.conf import settings
            def offline_context():
                from project.models import Company
                for theme in set(Company.objects.values_list('theme', flat=True)):
                    yield {'THEME': theme, 'STATIC_URL': settings.STATIC_URL}
```

```{eval-rst}
.. attribute:: DJ_CINCH["OFFLINE_MANIFEST"]

    :Default: ``manifest.json``

    The name of the file to be used for saving the names of the files
    compressed offline.
```

```{eval-rst}
.. attribute:: DJ_CINCH["OFFLINE_MANIFEST_STORAGE"]

    :Default: ``dj_cinch.storage.OfflineManifestFileStorage``

    The dotted path to a Django Storage backend to be used to save the
    offline manifest.

    By default, the file configured with
    :attr:`~django.conf.settings.DJ_CINCH["OFFLINE_MANIFEST"]` will be stored
    into :attr:`~django.conf.settings.DJ_CINCH["OUTPUT_DIR"]`.

    An example to output the manifest into the project's root directory::

        # project/settings.py:
        DJ_CINCH["OFFLINE_MANIFEST_STORAGE"] = 'project.module.PrivateOfflineManifestFileStorage'

        # project/module.py:
        from dj_cinch.storage import OfflineManifestFileStorage
        from django.conf import settings
        class PrivateOfflineManifestFileStorage(OfflineManifestFileStorage):
            location = settings.BASE_DIR
```

```{eval-rst}
.. attribute:: DJ_CINCH["OFFLINE_WORKERS"]

    :Default: ``None``

    The number of blocks that ``manage.py compress`` compresses at the same time.
    ``--workers`` overrides it for one run.

    By default it is 4, but a block that waits for a command or a remote storage
    doesn't count, so there can be as many blocks as the computer has CPUs. A
    number is an exact limit, for example if every command needs a lot of memory.

    A custom backend or filter that waits for something else can say so::

        from dj_cinch.offline.workers import waiting

        with waiting():
            result = subprocess.run(command, capture_output=True)
```

```{eval-rst}
.. attribute:: DJ_CINCH["OFFLINE_MANIFEST_STORAGE_ALIAS"]

    :Default: ``'dj_cinch-offline'``

    The alias into Django's ``STORAGES`` setting that will be used to save
    the offline manifest.

    If ``STORAGES`` has this alias, dj-cinch uses that storage. Otherwise it
    uses the one in ``DJ_CINCH["OFFLINE_MANIFEST_STORAGE"]``.
```

```{eval-rst}
.. attribute:: DJ_CINCH["URL_PLACEHOLDER"]

    :Default: ``'/__cinch_url_placeholder__/'``

    What the offline manifest contains instead of ``DJ_CINCH["URL"]``. The real
    URL is put in when a page is rendered, so the URL can change without running
    ``manage.py compress`` again.
```

```{eval-rst}
.. attribute:: DJ_CINCH["WHITENOISE"]

    :Default: ``True``

    Set WhiteNoise's ``WHITENOISE_IMMUTABLE_FILE_TEST`` when Django starts, so that
    browsers keep the combined files forever. Nothing happens if WhiteNoise's middleware
    isn't installed, or if your settings already have it. See :ref:`whitenoise`.
```
