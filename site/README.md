# GitHub Pages viewer

[Open the site](https://userdevtec.github.io/revit-records/). The browser downloads Pyodide and a ZIP of the Python reader from this site. Each import gets a fresh worker and an in-memory filesystem. The worker passes the standalone HTML back to a sandboxed frame and exits. The page has no model upload endpoint. Saved HTML contains the decoded model and can include sensitive values.

Use trusted files. Test coverage focuses on Revit 2026. A browser can exhaust memory on projects that the desktop app can handle. Use the desktop reader if you need the diagnostic files or the classic software view.

For the tested centred steel splices, open the RVT alone. For unsupported steel details you can optionally include a matching C# Fine-view JSONL. The reference layer adds missing steel meshes only and displays its source. See [steel and systems](../examples/systems/README.md) for limitations and examples.

## Share a model view

Choose an example, then copy the address bar. The [pump set](https://userdevtec.github.io/revit-records/atlas/networks/pump-set-3/), [twelve-bolt connection](https://userdevtec.github.io/revit-records/steel-joints/twelve-bolts/) and [clash review](https://userdevtec.github.io/revit-records/view-filters/clash-review/) open directly. Category filters and paired placement mode use optional query parameters. Camera position, text searches and selected objects stay outside the URL.

Local imports use the generic path `/local/`. Reloading it requires choosing the file again. Model data and filenames stay out of public links.

The build creates a directory index for every public view and writes their mapping to `routes.js`. Existing HTML links redirect to the corresponding example. Rebuild the atlas before building the site whenever its template, catalog or controls change. Check for duplicate slugs and review obsolete route folders if renaming examples.

## Build locally

Run these commands from the repository root with Python and npm installed.

~~~sh
npm install --prefix output/site-tools --no-audit --no-fund pyodide@0.27.7
python -m pip wheel --no-deps -w output/site-tools olefile==0.47
python -c "import urllib.request;urllib.request.urlretrieve('https://raw.githubusercontent.com/pyodide/pyodide/0.27.7/LICENSE','output/site-tools/LICENSE-pyodide.txt')"
python site/build.py
python -m http.server 8000 --bind 127.0.0.1 --directory output/pages
~~~

Browse to http://127.0.0.1:8000/ and exercise the house example, then try a trusted RVT and an RFA. Check element selection and open a downloaded HTML after closing the server.

GitHub Pages serves the root of the gh-pages branch. To update it, use a checkout of that branch at output/pages before running the build. Review the diff and publish only the generated site. The bundled examples come from synthetic models. Do not copy user reports into the site directory.

The [Pyodide runtime](https://github.com/pyodide/pyodide/tree/0.27.7) is distributed with its MPL license. The reader archive includes olefile and its license.

## Search and page previews

The homepage lets visitors choose a file or explore an example without fetching a sample model on first load. The [example directory](https://userdevtec.github.io/revit-records/examples/) has static links and a client-side search. The query stays in the directory URL so a filtered list can be bookmarked.

The build uses `discovery.py` to generate titles, descriptions, canonical links, structured data and [sitemap.xml](https://userdevtec.github.io/revit-records/sitemap.xml). Update its SITE constant for a different deployment. Public pages use the same site preview image. Local imports have a noindex directive and do not appear in the sitemap. The hero diagram is an illustration of the sample building.

When the public site changes, the verified site owner can submit the sitemap in Google Search Console and review indexing, queries and clicks there. No visitor tracking is built into the viewer.
