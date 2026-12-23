# Read a Revit model offline

Start with [the combined project](combined2/index.html). Download the HTML using GitHub’s download button and open it locally. Each file contains its own viewer and data. Drag to rotate, zoom with the wheel and click an object to inspect its fields. Try searching for Perforated or filtering by Floors.

![Offline view of the combined example](preview.png)

The first examples isolate one feature at a time. Compare the two combined projects to see which fields change. For the service runs, variant 0 is horizontal and variant 1 rises by 300 mm. All 23 projects and six families were generated in Revit 2026. [Rebuild the source files](../../tools/revit/generate_complex.py) or inspect the [comparison counts](checks.json).

| Example | What to look for | Decoded data | Geometry in mm |
|---|---|---|---|
| [arc0](arc0/index.html) | Follow a wall centreline from start through midpoint to end | [JSON](arc0/model.json) | [OBJ](arc0/geometry.obj) |
| [cut0](cut0/index.html) | Join a rectangular opening to its host wall | [JSON](cut0/model.json) | [OBJ](cut0/geometry.obj) |
| [void0](void0/index.html) | Subtract one inner ring from a slab | [JSON](void0/model.json) | [OBJ](void0/geometry.obj) |
| [grid0](grid0/index.html) | Compare three grids and a model line | [JSON](grid0/model.json) | [OBJ](grid0/geometry.obj) |
| [Insert](Insert/index.html) | A shared rectangular extrusion | [JSON](Insert/model.json) | [OBJ](Insert/geometry.obj) |
| [Carrier](Carrier/index.html) | An extrusion with a shared child | [JSON](Carrier/model.json) | [OBJ](Carrier/geometry.obj) |
| [nested0](nested0/index.html) | Follow parent, child and type IDs in a project | [JSON](nested0/model.json) | [OBJ](nested0/geometry.obj) |
| [combined1](combined1/index.html) | Combine both cuts, a curved wall, grids and a rotated assembly | [JSON](combined1/model.json) | [OBJ](combined1/geometry.obj) |
| [combined2](combined2/index.html) | Change the radius, dimensions, angles and positions | [JSON](combined2/model.json) | [OBJ](combined2/geometry.obj) |
| [ceiling0](ceiling0/index.html) | Ceiling outline and offset | [JSON](ceiling0/model.json) | [OBJ](ceiling0/geometry.obj) |
| [ceiling1](ceiling1/index.html) | Ceiling outline and offset | [JSON](ceiling1/model.json) | [OBJ](ceiling1/geometry.obj) |
| [roof0](roof0/index.html) | Flat footprint roof and level offset | [JSON](roof0/model.json) | [OBJ](roof0/geometry.obj) |
| [roof1](roof1/index.html) | Flat footprint roof and level offset | [JSON](roof1/model.json) | [OBJ](roof1/geometry.obj) |
| [pipe0](pipe0/index.html) | Pipe axis and diameter | [JSON](pipe0/model.json) | [OBJ](pipe0/geometry.obj) |
| [pipe1](pipe1/index.html) | Pipe axis and diameter | [JSON](pipe1/model.json) | [OBJ](pipe1/geometry.obj) |
| [duct0](duct0/index.html) | Duct axis and section | [JSON](duct0/model.json) | [OBJ](duct0/geometry.obj) |
| [duct1](duct1/index.html) | Duct axis and section | [JSON](duct1/model.json) | [OBJ](duct1/geometry.obj) |
| [tray0](tray0/index.html) | Cable tray axis and section | [JSON](tray0/model.json) | [OBJ](tray0/geometry.obj) |
| [tray1](tray1/index.html) | Cable tray axis and section | [JSON](tray1/model.json) | [OBJ](tray1/geometry.obj) |
| [conduit0](conduit0/index.html) | Conduit axis and diameter | [JSON](conduit0/model.json) | [OBJ](conduit0/geometry.obj) |
| [conduit1](conduit1/index.html) | Conduit axis and diameter | [JSON](conduit1/model.json) | [OBJ](conduit1/geometry.obj) |
| [circle0](circle0/index.html) | Round slab made of two semicircles | [JSON](circle0/model.json) | [OBJ](circle0/geometry.obj) |
| [circle1](circle1/index.html) | Round slab with an off-centre circular cut | [JSON](circle1/model.json) | [OBJ](circle1/geometry.obj) |
| [equipment0](equipment0/index.html) | Four categories with type lengths and instance text | [JSON](equipment0/model.json) | [OBJ](equipment0/geometry.obj) |
| [equipment1](equipment1/index.html) | Four categories with type lengths and instance text | [JSON](equipment1/model.json) | [OBJ](equipment1/geometry.obj) |
| [Drum](Drum/index.html) | Furniture with a round extrusion | [JSON](Drum/model.json) | [OBJ](Drum/geometry.obj) |
| [Locker](Locker/index.html) | Casework | [JSON](Locker/model.json) | [OBJ](Locker/geometry.obj) |
| [Panel](Panel/index.html) | Electrical equipment | [JSON](Panel/model.json) | [OBJ](Panel/geometry.obj) |
| [Unit](Unit/index.html) | Mechanical equipment | [JSON](Unit/model.json) | [OBJ](Unit/geometry.obj) |
