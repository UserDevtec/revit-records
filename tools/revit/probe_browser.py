import os, clr, traceback

root = os.environ["REVIT_FIXTURES"]
if not os.path.isdir(root):
    os.makedirs(root)
clr.AddReferenceToFileAndPath(
    os.path.abspath(
        os.path.join(
            os.path.dirname(__file__), "..", "..", "native", "RevitRecords.dll"
        )
    )
)
from RevitRecords import ProjectBrowser

try:
    doc = __revit__.Application.OpenDocumentFile(os.environ["BROWSER_SAMPLE"])
    try:
        ProjectBrowser.WritePlacements(doc, os.path.join(root, "placements.json"))
        ProjectBrowser.WriteInventory(doc, os.path.join(root, "inventory.jsonl"))
    finally:
        doc.Close(False)
except:
    with open(os.path.join(root, "error.txt"), "w") as log:
        log.write(traceback.format_exc())
    raise
