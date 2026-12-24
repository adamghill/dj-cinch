(behind-the-scenes)=
(behind_the_scenes)=

# Behind the Scenes

This document assumes you already have an up and running instance of
dj-assets, and that you understand how to use it in your templates.
The goal is to explain what the main template tag, {% compress %}, does
behind the scenes, to help you debug performance problems for instance.

## Offline compression

If offline compression is activated, the {% compress %} tag will try to
retrieve the compressed version of its content from the offline manifest
cache. It renders the template code inside the block, but doesn't parse the HTML
or check the files, so it doesn't even know which files are concerned.
The offline cache manifest is just a json file, stored on disk inside the
directory that holds the compressed files. The format of the manifest is simply
a key-value dictionary, with the hash of the rendered content and the tag's arguments being the key,
and the HTML containing the element code for the combined file or piece of code
being the value. The `compress` management command generates the
offline manifest as well as the combined files referenced in the manifest.

If offline compression is enabled and the hash can not be found inside the
manifest, {% compress %} will raise an `OfflineGenerationError`.

If offline compression is disabled, the following happens:

## First step: parsing and file list

A compressor instance is created, which in turns instantiates the HTML parser.
The parser is used to determine a file or code hunk list. Each process remembers the
files of a block for up to 10 seconds, unless `DEBUG` is on. Each file mtime is
checked, first in cache and then on disk. The mtimes, the content of the block and the
settings that change the output determine a unique cache key.

## Second step: Checking the "main" cache

dj-assets checks if it can get some info about the combined file/hunks
corresponding to its instance, using the cache key obtained in the previous
step. The cache content here will actually be the HTML containing the final
element code, just like in the offline step before.

Everything stops here if the cache entry exists.

## Third step: Generating the combined file if needed

The file is generated if necessary. All precompilers are called and all
filters are executed, and a hash is determined from the contents. This in
turns helps determine the file name, which is only saved if it didn't exist
already. Then the HTML output is returned (and also saved in the cache).
And that's it!
