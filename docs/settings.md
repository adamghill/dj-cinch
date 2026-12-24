(settings)=

# Settings

```{eval-rst}
.. currentmodule:: django.conf.settings
```

dj-assets has a number of settings that control its behavior.
They are configured as keys in the ``DJ_ASSETS`` dictionary inside your
``django.conf.settings``, and they've been given sensible defaults.

## Base settings

```{eval-rst}
.. attribute:: DJ_ASSETS["ENABLED"]

    :default: the opposite of ``DEBUG``

    Boolean that decides if compression will happen. To test compression
    when ``DEBUG`` is ``True`` ``DJ_ASSETS["ENABLED"]`` must also be set to
    ``True``.

    When ``DJ_ASSETS["ENABLED"]`` is ``False`` the input will be rendered without
    any compression except for code with a mimetype matching one listed in the
    :attr:`~django.conf.settings.DJ_ASSETS["PRECOMPILERS"]` setting. These
    matching files are still passed to the precompiler before rendering.

    An example for some javascript and coffeescript.

    .. code-block:: django

        {% load compress %}

        {% compress js %}
        <script type="text/javascript" src="/static/js/site-base.js" />
        <script type="text/coffeescript" charset="utf-8" src="/static/js/awesome.coffee" />
        {% endcompress %}

    With ``DJ_ASSETS["ENABLED"]`` set to ``False`` this would give you something
    like this::

        <script type="text/javascript" src="/static/js/site-base.js"></script>
        <script type="text/javascript" src="/static/CACHE/js/awesome.8dd1a2872443.js" charset="utf-8"></script>
```

```{eval-rst}
.. attribute:: DJ_ASSETS["URL"]

    :Default: ``STATIC_URL``

    Controls the URL that linked files will be read from and compressed files
    will be written to.
```

```{eval-rst}
.. attribute:: DJ_ASSETS["ROOT"]

    :Default: ``STATIC_ROOT``

    Controls the absolute file path that linked static will be read from and
    compressed static will be written to when using the default
    :attr:`~django.conf.settings.DJ_ASSETS["STORAGE"]`
    ``dj_assets.storage.CompressorFileStorage``.
```

```{eval-rst}
.. attribute:: DJ_ASSETS["OUTPUT_DIR"]

    :Default: ``'CACHE'``

    Controls the directory inside :attr:`~django.conf.settings.DJ_ASSETS["ROOT"]`
    that compressed files will be written to.
```

```{eval-rst}
.. attribute:: DJ_ASSETS["SRI_HASHES"]

    :Default: ``()``

    An iterable of hash algorithm names to include as Subresource Integrity (SRI)
    values on compiled ``<script>`` and ``<link rel="stylesheet">`` tags.
    Supported values are ``"sha256"``, ``"sha384"``, and ``"sha512"``. When empty,
    SRI attributes are not added.

    Example::

        DJ_ASSETS["SRI_HASHES"] = ("sha384",)

    Example with multiple hashes::

        DJ_ASSETS["SRI_HASHES"] = ("sha256", "sha384", "sha512")
```

```{eval-rst}
.. attribute:: DJ_ASSETS["SRI_CROSSORIGIN"]

    :Default: ``None``

    Optional ``crossorigin`` attribute value to include alongside SRI hashes.
    Common values are ``"anonymous"`` or ``"use-credentials"``. When unset, the
    attribute is omitted.
```

## Backend settings

```{eval-rst}
.. attribute:: DJ_ASSETS["BACKENDS"]

    :default: ``{'css': {'BACKEND': 'dj_assets.backends.filters.FiltersBackend', 'FILTERS': ['dj_assets.filters.css_default.CssAbsoluteFilter']}, 'js': {'BACKEND': 'dj_assets.backends.filters.FiltersBackend', 'FILTERS': []}}``

    A mapping of resource kinds to backend configuration dictionaries. Each
    dictionary must contain a ``BACKEND`` key with the dotted path to a class
    implementing ``dj_assets.backends.base.BaseCompressorBackend``. Other keys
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

    - ``dj_assets.backends.default.SimpleCompressorBackend`` -- returns the
      content unchanged.
    - ``dj_assets.backends.filters.FiltersBackend`` -- applies a list of
      filter classes (the legacy filter API) in order. Accepts ``FILTERS`` with
      the list of filter classes to apply.

    Bundling JSX/React with ``esbuild`` doesn't need a custom backend, see
    :ref:`reactjs-support`.
```



### Built-in filters

The following filter classes remain available and can be referenced from
a `FiltersBackend` configuration:

- `dj_assets.filters.css_default.CssAbsoluteFilter` -- normalizes URLs in
  CSS `url()` statements and appends a cache-busting hash.
- `dj_assets.filters.css_default.CssRelativeFilter` -- same as above, but
  uses relative paths instead of `DJ_ASSETS["URL"]`.
- `dj_assets.filters.minify.CssFilter` -- minifies CSS output (requires the
  `minify` extra).
- `dj_assets.filters.minify.JsFilter` -- minifies JavaScript output (requires the
  `minify` extra).

Custom filters can be written by subclassing `dj_assets.filters.FilterBase`,
`dj_assets.filters.CommandInputFilter` (for precompilers), or
`dj_assets.filters.CommandOutputFilter` (for final-output command tools) and
implementing `input` and/or `output` methods. `CommandInputFilter` was
formerly named `CompilerFilter`.

```{eval-rst}
.. attribute:: DJ_ASSETS["PRECOMPILERS"]

    :Default: ``()``

    An iterable of two-tuples whose first item is the mimetype of the files or
    hunks you want to compile with the command or filter specified as the second
    item:

    #. mimetype
        The mimetype of the file or inline code that should be compiled.

    #. command_or_filter
        The command to call on each of the files. Modern Python string
        formatting will be provided for the two placeholders ``{infile}`` and
        ``{outfile}`` whose existence in the command string also triggers the
        actual creation of those temporary files. If not given in the command
        string, dj-assets will use ``stdin`` and ``stdout`` respectively
        instead.

        Alternatively, you may provide the fully qualified class name of a
        filter you wish to use as a precompiler.

    Example::

        DJ_ASSETS["PRECOMPILERS"] = (
            ('text/coffeescript', 'coffee --compile --stdio'),
            ('text/less', 'lessc {infile} {outfile}'),
            ('text/x-sass', 'sass {infile} {outfile}'),
            ('text/x-scss', 'sass --scss {infile} {outfile}'),
            ('text/stylus', 'stylus < {infile} > {outfile}'),
            ('text/foobar', 'path.to.MyPrecompilerFilter'),
        )

    .. note::
        Depending on the implementation, some precompilers might not support
        outputting to something else than ``stdout``, so you'll need to omit the
        ``{outfile}`` parameter when working with those. For instance, if you
        are using the Ruby version of lessc, you'll need to set up the
        precompiler like this::

            ('text/less', 'lessc {infile}'),

    With that setting (and `CoffeeScript <http://coffeescript.org/>`__ installed), you could add the following
    code to your templates:

    .. code-block:: django

        {% load compress %}

        {% compress js %}
        <script type="text/coffeescript" charset="utf-8" src="/static/js/awesome.coffee" />
        <script type="text/coffeescript" charset="utf-8">
        # Functions:
        square = (x) -> x * x
        </script>
        {% endcompress %}

    This would give you something like this::

        <script type="text/javascript" src="/static/CACHE/js/output.8dd1a2872443.js" charset="utf-8"></script>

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

        <link rel="stylesheet" href="/static/CACHE/css/output.8ccf8d877f18.css" type="text/css" charset="utf-8">

    .. _less: http://lesscss.org/
    .. _CoffeeScript: http://coffeescript.org/
```

```{eval-rst}
.. attribute:: DJ_ASSETS["STORAGE"]

    :Default: ``'dj_assets.storage.CompressorFileStorage'``

    The dotted path to a Django Storage backend to be used to save the
    compressed files.

    dj-assets ships with some additional storage backends:

    * ``'dj_assets.storage.GzipCompressorFileStorage'``

      A subclass of the default storage backend, which will additionally
      create ``*.gz`` files of each of the compressed files.

    * ``'dj_assets.storage.ZstdCompressorFileStorage'``

      A subclass of the default storage backend, which will additionally
      create ``*.zst`` files of each of the compressed files using zstandard
      compression. Requires Python 3.14+ (uses the stdlib ``compression.zstd``
      module).
```

```{eval-rst}
.. attribute:: DJ_ASSETS["STORAGE_ALIAS"]

    :Default: ``'dj_assets'``

    The alias into Django's ``STORAGES`` setting that will be used to save
    compressed files.

    If directly set by the user in ``STORAGES``, Compressor will use this
    storage, otherwise it otherwise will set a default storage, given by
    ``DJ_ASSETS["STORAGE"]``.
```

## Caching settings

```{eval-rst}
.. attribute:: DJ_ASSETS["CACHE_BACKEND"]

    :Default: ``"default"``

    The cache to use by dj-assets. Must be a cache alias specified in
    your ``CACHES`` setting.
```

```{eval-rst}
.. attribute:: DJ_ASSETS["REBUILD_TIMEOUT"]

    :Default: ``2592000`` (30 days in seconds)

    The period of time after which the compressed files are rebuilt even if
    no file changes are detected.
```

```{eval-rst}
.. attribute:: DJ_ASSETS["MINT_DELAY"]

    :Default: ``30`` (seconds)

    The upper bound on how long any compression should take to run. Prevents
    dog piling, should be a lot smaller than
    :attr:`~django.conf.settings.DJ_ASSETS["REBUILD_TIMEOUT"]`.
```

```{eval-rst}
.. attribute:: DJ_ASSETS["MTIME_DELAY"]

    :Default: ``10``

    The amount of time (in seconds) to cache the modification timestamp of a
    file. Should be smaller than
    :attr:`~django.conf.settings.DJ_ASSETS["REBUILD_TIMEOUT"]` and
    :attr:`~django.conf.settings.DJ_ASSETS["MINT_DELAY"]`.

    Unless ``DEBUG`` is on, each process also remembers which files a block
    refers to for this long, but at most 10 seconds. ``0`` turns that off.
```

```{eval-rst}
.. attribute:: DJ_ASSETS["COMMAND_TIMEOUT"]

    :Default: ``60``

    The number of seconds a precompiler or command filter may take. A command that
    takes longer is stopped and raises an error, so it can't block a web worker
    forever. ``None`` waits without a limit.
```

```{eval-rst}
.. attribute:: DJ_ASSETS["CACHEABLE_PRECOMPILERS"]

    :Default: ``()``

    An iterable of precompiler mimetypes as defined in :attr:`~django.conf.settings.DJ_ASSETS["PRECOMPILERS"]`
    for which the compiler output can be cached based solely on the contents
    of the input file. This lets dj-assets avoid recompiling unchanged
    files. Caching is appropriate for compilers such as CoffeeScript where files
    are compiled one-to-one, but not for compilers such as SASS that have an
    ``import`` mechanism for including one file from another. If caching is enabled
    for such a compiler, dj-assets will not know to recompile files when a file
    they import is modified.
```

```{eval-rst}
.. attribute:: DJ_ASSETS["DEBUG_TOGGLE"]

    :Default: None

    The name of the GET variable that toggles the debug mode and prevents Django
    Compressor from performing the actual compression. Only useful for debugging.

    .. warning::

        Don't use this option in production!

        An easy convention is to only set it depending on the ``DEBUG`` setting::

            if DEBUG:
                DJ_ASSETS["DEBUG_TOGGLE"] = 'whatever'

    .. note::

        This only works for pages that are rendered using the
        `RequestContext <http://docs.djangoproject.com/en/dev/ref/templates/api/#django.template.RequestContext>`__
        and the ``django.core.context_processors.request`` context processor.
```

```{eval-rst}
.. attribute:: DJ_ASSETS["CACHE_KEY_FUNCTION"]

    :Default: ``'dj_assets.cache.simple_cachekey'``

    The function to use when generating the cache key. The function must take
    one argument which is the partial key based on the source's hex digest.
    It must return the full key as a string.
```

## Offline settings

```{eval-rst}
.. attribute:: DJ_ASSETS["OFFLINE"]

    :Default: ``False``

    Boolean that decides if compression should be done outside of the
    request/response loop. See :ref:`offline_compression` for details.
```



```{eval-rst}
.. attribute:: DJ_ASSETS["OFFLINE_CONTEXT"]

    :Default: ``{'STATIC_URL': settings.STATIC_URL}``

    The context to be used by the ``compress`` management command when rendering
    the contents of ``{% compress %}`` template tags and saving the result in the
    offline cache.

    If available, the ``STATIC_URL`` setting is also added to the context.

    .. note::

        It is also possible to perform offline compression for multiple
        contexts by providing a list or tuple of dictionaries, or by providing
        a dotted string pointing to a generator function.

        This makes it easier to generate contexts dynamically for situations
        where a user might be able to select a different theme in their user
        profile, or be served different stylesheets based on other criteria.

        An example of multiple offline contexts by providing a list or tuple::

            # project/settings.py:
            DJ_ASSETS["OFFLINE_CONTEXT"] = [
                {'THEME': 'plain', 'STATIC_URL': STATIC_URL},
                {'THEME': 'fancy', 'STATIC_URL': STATIC_URL},
                # ...
            ]

        An example of multiple offline contexts generated dynamically::

            # project/settings.py:
            DJ_ASSETS["OFFLINE_CONTEXT"] = 'project.module.offline_context'

            # project/module.py:
            from django.conf import settings
            def offline_context():
                from project.models import Company
                for theme in set(Company.objects.values_list('theme', flat=True)):
                    yield {'THEME': theme, 'STATIC_URL': settings.STATIC_URL}
```

```{eval-rst}
.. attribute:: DJ_ASSETS["OFFLINE_MANIFEST"]

    :Default: ``manifest.json``

    The name of the file to be used for saving the names of the files
    compressed offline.
```

```{eval-rst}
.. attribute:: DJ_ASSETS["OFFLINE_MANIFEST_STORAGE"]

    :Default: ``dj_assets.storage.OfflineManifestFileStorage``

    The dotted path to a Django Storage backend to be used to save the
    offline manifest.

    By default, the file configured with
    :attr:`~django.conf.settings.DJ_ASSETS["OFFLINE_MANIFEST"]` will be stored
    into :attr:`~django.conf.settings.DJ_ASSETS["OUTPUT_DIR"]`.

    An example to output the manifest into the project's root directory::

        # project/settings.py:
        DJ_ASSETS["OFFLINE_MANIFEST_STORAGE"] = 'project.module.PrivateOfflineManifestFileStorage'

        # project/module.py:
        from dj_assets.storage import OfflineManifestFileStorage
        from django.conf import settings
        class PrivateOfflineManifestFileStorage(OfflineManifestFileStorage):
            def __init__(self, *args, **kwargs):
                super().__init__(settings.BASE_DIR, None, *args, **kwargs)
```

```{eval-rst}
.. attribute:: DJ_ASSETS["OFFLINE_WORKERS"]

    :Default: ``None``

    The number of blocks that ``manage.py compress`` compresses at the same time.
    ``--workers`` overrides it for one run.

    By default it is 4, but a block that waits for a command or a remote storage
    doesn't count, so there can be as many blocks as the computer has CPUs. A
    number is an exact limit, for example if every command needs a lot of memory.

    A custom backend or filter that waits for something else can say so::

        from dj_assets.offline.workers import waiting

        with waiting():
            result = subprocess.run(command, capture_output=True)
```

```{eval-rst}
.. attribute:: DJ_ASSETS["OFFLINE_MANIFEST_STORAGE_ALIAS"]

    :Default: ``'dj_assets-offline'``

    The alias into Django's ``STORAGES`` setting that will be used to save
    compressed files.

    If directly set by the user in ``STORAGES``, Compressor will use this
    storage, otherwise it otherwise will set a default storage, given by
    ``DJ_ASSETS["OFFLINE_MANIFEST_STORAGE"]``.
```
