(usage)=

# Usage

```django
{% load compress %}
{% compress <js/css> [<file/inline/preload> [block_name]] %}
<html of inline or linked JS/CSS>
{% endcompress %}
```

## Examples

Basic example:

> ```django
> {% compress css %}
> <link rel="stylesheet" href="/static/css/one.css" type="text/css" charset="utf-8">
> <style type="text/css">p { border:5px solid green;}</style>
> <link rel="stylesheet" href="/static/css/two.css" type="text/css" charset="utf-8">
> {% endcompress %}
> ```

Result:

> ```django
> <link rel="stylesheet" href="/static/CACHE/css/output.f7c661b7a124.css" type="text/css">
> ```

Adding the `inline` parameter will put the content directly to the
rendered page instead of a file:

> ```django
> {% compress js inline %}
> <script src="/static/js/one.js" type="text/javascript" charset="utf-8"></script>
> <script type="text/javascript" charset="utf-8">obj.value = "value";</script>
> {% endcompress %}
> ```

Result:

> ```django
> <script>
> obj = {};
> obj.value = "value";
> </script>
> ```

Adding the `preload` parameter will generate the preload tag for the compressed resource in the template:

> ```django
> {% compress js preload %}
> <script src="/static/js/one.js" type="text/javascript" charset="utf-8"></script>
> {% endcompress %}
> ```

Result:

> ```django
> <link rel="preload" href="/static/CACHE/js/d01466eb4fc6.js" as="script" />
> ```

Subresource Integrity (SRI) can be enabled for compiled file outputs:

> ```django
> # settings.py
> DJ_CINCH["SRI_HASHES"] = ("sha384",)
> DJ_CINCH["SRI_CROSSORIGIN"] = "anonymous"
> ```
>
> ```django
> {% compress js %}
> <script src="/static/js/one.js" type="text/javascript" charset="utf-8"></script>
> {% endcompress %}
> ```

Result:

> ```django
> <script src="/static/CACHE/js/output.f7c661b7a124.js" integrity="sha384-..." crossorigin="anonymous"></script>
> ```

Specifying a `block_name` will change the output filename. It can also be
accessed in the {ref}`post_compress signal <signals>` in the `context` parameter.

> ```django
> {% compress js file base %}
> <script src="/static/js/one.js" type="text/javascript" charset="utf-8"></script>
> <script type="text/javascript" charset="utf-8">obj.value = "value";</script>
> {% endcompress %}
> ```

Result:

> ```django
> <script src="/static/CACHE/js/base.3f33b9146e12.js"></script>
> ```

Javascript `async` and `defer` are supported:

> ```django
> {% compress js %}
> <script src="/static/js/one.js" async></script>
> {% endcompress %}
> {% compress js %}
> <script src="/static/js/one.js" defer></script>
> {% endcompress %}
> ```

Result:

> ```django
> <script src="/static/CACHE/js/output.ccbb802fbf33.js" async></script>
> <script src="/static/CACHE/js/output.5bd495b0eb05.js" defer></script>
> ```

:::{note}
Remember that dj-cinch will try to {ref}`group outputs by media <css_notes>`.
:::

`nomodule` is kept too, and these scripts are only combined with each other. `preload` leaves them out,
because browsers that support it don't run them.

Scripts that can't be combined stay in their place, exactly as they are: modules
(`type="module"`), import maps, JSON, templates, and any other `type` that isn't JavaScript. They
aren't compressed. To process such a type, add a
{attr}`precompiler <django.conf.settings.DJ_CINCH["PRECOMPILERS"]>` for it. `preload` leaves them
out, because the same block is on the page a second time without `preload`.

A Content Security Policy `nonce` is kept, and it doesn't stop the output from being cached:

> ```django
> {% compress js inline %}
> <script nonce="{{ csp_nonce }}">obj.value = "value";</script>
> {% endcompress %}
> ```

With offline compression, always write the attribute, even when the value can be empty. If you override
the `dj_cinch/*.html` templates, add `compressed.nonce` to them.

Linked files **must** be accessible via
{attr}`~django.conf.settings.DJ_CINCH["URL"]`.

If the {attr}`~django.conf.settings.DJ_CINCH["ENABLED"]` setting is `False`
(defaults to the opposite of DEBUG) the `compress` template tag does nothing
and simply returns exactly what it was given.

:::{note}
If you've configured any
{attr}`precompilers <django.conf.settings.DJ_CINCH["PRECOMPILERS"]>`,
setting {attr}`~django.conf.settings.DJ_CINCH["ENABLED"]` to `False` won't
affect the processing of those files. Only the configured backend filters
will be disabled.
:::

A file that can't be compressed, because it doesn't exist or is on another site, raises an
`UncompressableFileError`, whether `DEBUG` is on or off. Leave such a tag out of the block.

:::{warning}
For production sites it is **strongly recommended** to use a real cache
backend such as [memcached] to speed up the checks of compressed files.
Make sure you set your Django cache backend appropriately (also see
{attr}`~django.conf.settings.DJ_CINCH["CACHE_BACKEND"]` and
Django's [caching documentation]).
:::

(offline-compression)=
(offline_compression)=

## Offline Compression

dj-cinch has the ability to run the compression "offline",
i.e. outside of the request/response loop -- independent from user requests.
If offline compression is enabled, no new files are generated during a request
and the `{% compress %}` tag simply inserts links to the files in the
offline cache (see {ref}`behind_the_scenes` for details). This results in better
performance and enables certain deployment scenarios (see {ref}`scenarios`).

To use offline compression, enable the {attr}`django.conf.settings.DJ_CINCH["OFFLINE"]`
setting and then run the `compress` management command to compress your assets
and update the offline cache.

The command parses all templates that can be found with the template
loaders (as specified in the [TEMPLATES] setting) and looks for
`{% compress %}` blocks. If there are several Django engines, it does this for
each of them. It then will use the context as defined in
{attr}`django.conf.settings.DJ_CINCH["OFFLINE_CONTEXT"]` to render its
content. So if you use any variables inside the `{% compress %}` blocks,
make sure to list all values you require in `DJ_CINCH["OFFLINE_CONTEXT"]`.
It's similar to a template context and should be used if a variable is used
in the blocks, e.g.:

```django
{% load compress %}
{% compress js %}
<script type="text/javascript">
    alert("{{ greeting }}");
</script>
{% endcompress %}
```

Since this template requires a variable (`greeting`) you need to specify
this in your settings before using the `compress` management command:

```
DJ_CINCH["OFFLINE_CONTEXT"] = {
    'greeting': 'Hello there!',
}
```

The result of running the `compress` management command will be cached
in a file called `manifest.json`, next to the compressed files. The
{attr}`~django.conf.settings.DJ_CINCH["OFFLINE_MANIFEST_STORAGE"]` setting changes where it is
saved. Copy it to the server together with the compressed files.

(signals)=

## Signals

```{eval-rst}
.. function:: dj_cinch.signals.post_compress(sender, type, mode, context)
```

dj-cinch includes a `post_compress` signal that enables you to
listen for changes to your compressed CSS/JS. This is useful, for example, if
you need the exact filenames in a service worker. The signal
sends the following arguments:

`sender`

: Either `dj_cinch.css.CssCompressor` or `dj_cinch.js.JsCompressor`.

`type`

: Either "`js`" or "`css`".

`mode`

: "`file`", "`inline`" or "`preload`".

`context`

: The context dictionary used to render the output of the compress template
  tag.

  If `mode` is "`file`" or "`preload`" the dictionary named `compressed` in the
  context will contain a "`url`" key that maps to the relative URL for
  the compressed asset.

  If `type` is "`css`", the dictionary named `compressed` in the
  context will additionally contain a "`media`" key with a value of
  `None` if no media attribute is specified on the link/style tag and
  equal to that attribute if one is specified.

  Additionally, `context['compressed']['name']` will be the third
  positional argument to the template tag, if provided.

:::{note}
When compressing CSS, the `post_compress` signal will be called once for
every different media attribute on the tags within the `{% compress %}`
tag in question.
:::

(css-notes)=
(css_notes)=

## CSS Notes

All relative `url()` bits specified in linked CSS files are automatically
converted to absolute URLs while being processed. Any local absolute URLs (those
starting with a `'/'`) are left alone.

Stylesheets that are `@import`'d are not compressed into the main file.
They are left alone.

An `@import` only works above all other rules. If a stylesheet has one, and the stylesheets before it in
the block have rules, dj-cinch raises an `UncompressableFileError`, because browsers would ignore the
`@import` in the combined file. Replace it with a `<link>`, or give the stylesheet its own
`{% compress css %}` block.

If the media attribute is set on \<style> and \<link> elements, a separate
compressed file is created and linked for each media value you specified.
This allows the media attribute to remain on the generated link element,
instead of wrapping your CSS with @media blocks (which can break your own
@media queries or @font-face declarations). It also allows browsers to avoid
downloading CSS for irrelevant media types.

## Recommendations

- Use only relative or full domain absolute URLs in your CSS files.
- Avoid @import! Simply list all your CSS files in the HTML, they'll be combined anyway.

[caching documentation]: https://docs.djangoproject.com/en/stable/topics/cache/#memcached
[memcached]: https://memcached.org/
[templates]: https://docs.djangoproject.com/en/stable/ref/settings/#templates
