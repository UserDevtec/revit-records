"""Static page titles, share previews and crawlable example navigation."""

from pathlib import Path
from html import escape
import json
import hashlib

SITE = "https://userdevtec.github.io/revit-records/"
ASSETS = Path(__file__).parent
PAGES = {
    "": (
        "Free Revit Viewer for RVT and RFA Files",
        "Open Revit 2026 projects and families in your browser. Inspect 3D geometry, properties, sheets and schedules. Files stay on your device.",
    ),
    "local": (
        "Local model viewer",
        "Choose a trusted RVT or RFA file on your device to open it again.",
    ),
    "examples": (
        "Revit viewer examples",
        "Search interactive Revit examples by task or category. Explore building models, family parameters, construction details and drawing sheets.",
    ),
    "house": (
        "Four-storey Revit house in 3D",
        "Explore a four-storey house. Toggle grids and levels, rotate the model and select a wall or window to read its properties.",
    ),
    "Finishes": (
        "Wall materials and layers",
        "Inspect wall finishes, compare surface colors and cut through the wall to see its layers.",
    ),
    "DetailLevels": (
        "Revit family detail levels",
        "Switch between coarse, medium and fine detail to see which parts of a Revit family appear.",
    ),
    "Atlas": (
        "Revit category atlas",
        "Browse model categories and inspect element properties in the interactive Revit category atlas.",
    ),
    "Steel": (
        "Structural steel connections",
        "Examine steel plates, bolts and holes in a Revit connection.",
    ),
    "Systems": (
        "Revit building systems",
        "Inspect MEP systems, structural elements and their properties in a sample building model.",
    ),
    "Filters": (
        "Revit view filters",
        "Compare how visibility rules and element overrides change a model in different views.",
    ),
    "DrawingSet": (
        "Revit sheets, views and schedules",
        "Open the project browser to explore floor plans, sheets and schedules in a sample Revit project.",
    ),
    "Stages": (
        "Revit phases and worksets",
        "Compare existing, new, temporary and demolished walls. Isolate a workset and inspect the phase of each wall.",
    ),
    "Coordination": (
        "Workset visibility and linked phases",
        "Compare workset settings across five views. See how the host project maps phases to a linked Revit file.",
    ),
    "Details": (
        "Construction details in Revit",
        "Read a building detail with dimensions, notes, linework and hatches.",
    ),
    "Nested": (
        "Nested Revit families",
        "Select a nested component and inspect how its parameters connect to the parent family.",
    ),
    "Bay": (
        "Family reference planes",
        "Try a Revit family in 3D. Change its depth, switch between saved types and see the linked formula update locally in your browser.",
    ),
    "Plate": (
        "Parametric mounting plate",
        "Drag the bolt circle gauge in 3D. Change the hole spacing on a synthetic plate and see the linked dimensions update.",
    ),
    "Rail": (
        "Reference lines and dimensions",
        "Drag a reference plane or the end of a reference line to stretch a Revit family in 3D. Watch the geometry and dimensions update together.",
    ),
    "Support": (
        "Adjustable steel support",
        "Drag the top plane to change the post height. Watch the clamps repeat along the rail in this synthetic 3D family example.",
    ),
    "Reach": (
        "Two arm positions",
        "Choose between two angles for the same pin position along one axis. Drag a reference plane to recalculate a synthetic rotating arm in 3D.",
    ),
    "Pivot": (
        "Rotating reference line",
        "Drag a reference line endpoint to rotate a nested arm and follow its angle around a fixed pivot in this synthetic 3D example.",
    ),
}


def descriptions(routes, notes):
    result = {k: PAGES[k] for k in ("", "local", "examples")}
    for path, (demo, section, title) in routes.items():
        name, desc = PAGES[demo]
        if section or title:
            label = title or section
            if demo in ("Filters", "Coordination"):
                label = path.split("/")[-1].replace("-", " ").capitalize()
            if section and title:
                label += " · " + section
            name = label + " – " + name
            note = notes.get(path, "")
            if not note and section in ("Floor studies", "Wall studies"):
                note = (
                    "Rotate the "
                    + section.split()[0].lower()
                    + " in 3D and select it to inspect the shape, dimensions and stored properties."
                )
            if demo == "Coordination" and title != "all":
                note = "Switch between the study views to see how individual workset settings change which walls are visible."
            desc = label + ". " + (note or desc)
        result[path] = (name, desc)
    return result


def metadata(path, pair):
    title, description = pair
    title += " | Revit Records"
    url = SITE + (path + "/" if path else "")
    if path == "local":
        return (
            "<title>"
            + escape(title)
            + '</title><meta name="robots" content="noindex,nofollow"><meta name="description" content="'
            + escape(description)
            + '">'
        )
    schema = {
        "@context": "https://schema.org",
        "@type": "WebPage",
        "name": title,
        "description": description,
        "url": url,
        "inLanguage": "en",
    }
    if not path:
        schema.update(
            {
                "@type": "WebApplication",
                "name": "Revit Records",
                "applicationCategory": "DesignApplication",
                "operatingSystem": "Web browser",
                "offers": {"@type": "Offer", "price": "0", "priceCurrency": "EUR"},
            }
        )
    return f"""<title>{escape(title)}</title>
<meta name="description" content="{escape(description)}">
<link rel="canonical" href="{url}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Revit Records">
<meta property="og:title" content="{escape(title)}">
<meta property="og:description" content="{escape(description)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{SITE}preview.png">
<meta name="twitter:card" content="summary_large_image">
<script type="application/ld+json">{json.dumps(schema).replace("<",chr(92)+"u003c")}</script>"""


def render(out, index, routes, notes):
    pages = descriptions(routes, notes)
    (out / "icon.svg").write_bytes((ASSETS / "icon.svg").read_bytes())
    (out / "building.svg").write_bytes((ASSETS / "building.svg").read_bytes())
    (out / "preview.png").write_bytes((ASSETS / "preview.png").read_bytes())
    (out / "pages.js").write_text(
        "const routeInfo=" + json.dumps(pages, separators=(",", ":")) + ";",
        encoding="utf8",
    )
    index = index.replace(
        "/* welcome */", (ASSETS / "welcome.css").read_text(encoding="utf8")
    )
    revision = hashlib.sha256((out / "pages.js").read_bytes()).hexdigest()[:12]
    index = index.replace(
        '<script src="routes.js?',
        f'<script src="pages.js?v={revision}"></script><script src="routes.js?',
    )
    landing = (ASSETS / "home.html").read_text(encoding="utf8")
    for path, (name, desc) in pages.items():
        folder = out / path
        folder.mkdir(parents=True, exist_ok=True)
        base = "../" * len(path.split("/")) if path else "./"
        head = (
            f'<base href="{base}"><link rel="icon" href="icon.svg" type="image/svg+xml">'
            + metadata(path, (name, desc))
        )
        if path == "examples":
            cards = []
            for key in sorted(routes, key=lambda route: route.count("/")):
                heading, summary = pages[key]
                cards.append(
                    f'<a href="{key}/"><strong>{escape(heading)}</strong><span>{escape(summary)}</span></a>'
                )
            template = (ASSETS / "directory.html").read_text(encoding="utf8")
            page = template.replace("<!-- metadata -->", head).replace(
                "<!-- cards -->", "".join(cards)
            )
        else:
            page = index.replace("<title>Revit Records · Model viewer</title>", head, 1)
            if not path:
                page = page.replace("<!-- welcome -->", landing).replace(
                    '<iframe id="model"', '<iframe hidden id="model"'
                )
            summary = f'<h1 id="pageTitle">{escape(name)}</h1><p id="pageDescription">{escape(desc)}</p>'
            summary = summary.replace("<h1 ", "<h2 ").replace("</h1>", "</h2>")
            if path:
                page = page.replace(
                    '<span id="file"></span>', f'<h1 id="file">{escape(name)}</h1>'
                )
            page = page.replace("<!-- summary -->", summary)
        (folder / "index.html").write_text(page, encoding="utf8")
    urls = "".join(
        "<url><loc>" + SITE + (p + "/" if p else "") + "</loc></url>\n"
        for p in pages
        if p != "local"
    )
    (out / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + urls
        + "</urlset>",
        encoding="utf8",
    )
