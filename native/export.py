"""Run in a separate pyRevit batch instance. Input paths are explicit."""

import os
import clr

here = os.path.dirname(__file__)
clr.AddReferenceToFileAndPath(os.path.join(here, "RevitRecords.dll"))
from RevitRecords import Extractor

source = os.path.abspath(os.environ["REVIT_INPUT"])
if not source.lower().endswith((".rvt", ".rfa")):
    raise ValueError("Expected an RVT or RFA file")
target = os.path.abspath(os.environ["REVIT_OUTPUT"])
doc = __revit__.Application.OpenDocumentFile(source)
try:
    Extractor.Write(doc, target)
    if doc.IsFamilyDocument and os.environ.get('REVIT_STRUCTURE'):
        Extractor.WriteFamily(doc, os.path.abspath(os.environ['REVIT_STRUCTURE']))
finally:
    doc.Close(False)
