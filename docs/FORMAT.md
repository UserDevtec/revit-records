# Observed 2026 layout

Numbers are little-endian. Offsets start at zero. These observations describe the tested files and may change with the model.

1. Open the compound document with olefile. In large streams, retain the first 64,896 bytes of each 65,249-byte span. The intervening bytes have unknown meaning. Gzip checksums validate the reconstructed data in the tested files.
2. Inflate Global/ElemTable. A two-byte tag and four-byte count precede 40-byte rows and a tail of 24 + 32 × N bytes, where N is the first uint32 of the tail. Each row begins with a signed 64-bit ID.
3. Scan normalized Partitions streams for tag 0x0F28, four uint32 fields (flags, candidate record starts, L, candidate payload size), then a uint64 kind. Decode L minus 8 bytes of gzip. Check tag 0x0F21 and repeated L. Join adjacent blocks of the same kind before parsing records.
4. Records have a signed 64-bit ID, four additional bytes for kinds 102 and 103, a uint32 payload length, the payload and a repeated length. ID -1 marks a terminator. Keep partition and group alongside each ID.

## Candidate fields in kind 102

Offsets are relative to the payload. Tags below are raw bytes in file order. Geometry uses double precision values interpreted as feet. Multiply lengths by 304.8 to get millimetres.

| Tag | Candidate | Observed fields |
|---|---|---|
| e7 09 | Level | Elevation at 213 and 56 bytes before the payload end. Absolute offsets vary with the level name |
| 02 0f | Straight wall | Seven doubles starting 1342 bytes before the end give length, start XYZ and unit direction XYZ. The reference line elevation and base offset are separate. |
| 3f 08 | Floor | The tail contains indexed straight segments. The reader validates the loop before computing area. |

### Polygonal slabs

Read a uint32 at end minus 142 and subtract eight for the candidate edge count. Starting at end minus 250, step backwards 84 bytes per edge. Each tested entry begins with an eight-byte index, marker 0x01080004 and eight doubles. These give a negative length, a near-zero value, the start XYZ and a reversed unit vector. Add the signed length times that vector to the start to get the next vertex. Check each index, vector, endpoint and loop closure. Compute horizontal area by the shoelace formula in millimetres. Bounds are spans in X and Y. The tested records contain one straight-edged outer ring. The newer loop reader also recognizes multiple rings and paired semicircles. Sloped profiles remain unsupported.

### IDs and parameters

In the two tested element classes the marker fd 02 01 00 00 00 precedes the element ID and level ID. The type ID starts at marker plus 150 for walls and plus 122 for floors. Type names are candidate UTF-16LE strings on type records tagged 5b 02 or 41 08. Text fields have an int64 parameter ID followed by a uint32 code unit count and UTF-16LE text. Mark uses -1001203 and Comments uses -1010106. Tested length values are doubles immediately **before** the signed ID, including -1001105 for wall height, -1001108 for base offset and -1001951 for floor offset. These are local patterns and may match unrelated bytes. Parameter values are cross-checked against the API on generated projects.

## Common structures across the advanced examples

- **101, e5 05**. At byte 2 read a uint32 count. Each 22-byte entry starts with an int64 key. At B = 6 + 22 × count read the signed category ID. When B + 60 contains ff ff 61 01 ff ff ff ff f1 05, six doubles at B + 70 give low and high XYZ.
- **102, paths**. After 04 00 08 01 a line stores two parameters, an origin and a unit vector. Evaluate both endpoints as origin plus parameter times direction. For a wall arc the preceding int64 is one. Read two angles, two orthogonal unit vectors, radius and centre instead. See revit_records/geometry/primitives.py for checks and closed profiles.
- **102, c5 07**. After ff ff ff ff ca 07 read nine basis coefficients by row and a translation in feet. The geometry ID follows at marker + 102. The counted value slots start at +118. A symbol (e6 07) has slots following the counted name after ff ff ff ff e8 07. Join each slot to its definition (50 0c or 4f 0c) to select text, double, integer or ID. See revit_records/decode/parameters.py for variable fields.
- **103, 9e 08**. The geometry ID selects a cache. Candidate face frames begin with 04 00 08 00. Edges starting with 04 82 08 00 or e4 82 08 00 reference two frames. Each point has two UV pairs. Project through both frames and require agreement within 0.05 mm. Join the paths, fill planar loops by even-odd strips and connect compatible cylindrical arcs. Separate connected components before applying the placement and rejecting incompatible bounds. The parent envelope can include nested geometry.
- **Revisions**. When multiple partitions store one ID, prefer a unique save generation from Global/DocumentIncrementTable matching the element table row. Break ties by partition number. This heuristic is recorded in revisions.csv. Embedded family groups have separate ID scopes.

### Cones and alternate representations

A circular frame can store a radius or a cone half-angle. On a cylinder the second coordinate v is axial distance. On a cone it is distance along the slant starting at the apex. For half-angle a the projected radius is v × sin(a) and the axial distance is v × cos(a). Test the two interpretations against the neighbouring face at every point along the edge. Once accepted, keep the same interpretation for the rest of that frame.

The cache can contain overlapping representation variants. When multiple compatible components have identical extrema within 0.01 mm the reader chooses the first by face key and sets geometry_variant. This heuristic may discard a distinct component with the same bounds. Symbolic lines and nested objects can extend the saved envelope beyond the physical mesh. Use the independent surface comparison to catch overlapping alternatives and missing detail.

## Optional Ghidra inspection

Import layout.bin as raw bytes at base zero using a little-endian 64-bit language. Disable automatic code analysis. The file concatenates the first 512 container bytes, decoded element table and normalized partitions. Its addresses differ from physical RVT offsets. See layout.csv for partition bases.

Run [RfaLayout.java](../tools/ghidra/RfaLayout.java) with a writable report filename as its first script argument in Ghidra headless mode. The script defines table rows and block headers and independently checks the gzip data in this reconstructed layout. Compare each line with the ghidra, kind and decoded_size columns of blocks.csv.

## Multi-storey projects and larger models

- Wall types tagged 5b 02 can carry a counted name after ff ff ff ff be 10. The layer count precedes a series of 41-byte entries. Sum their initial doubles to get the nominal thickness. The mesh models simple orthogonal joins and rectangular openings. Curved host cuts and complex joins remain unresolved.
- In the tested hosted c5 07 records, the wall ID is at anchor + 99 and the sill offset at + 83. Width and height precede the signed built-in IDs by 16 bytes in the selected symbol. Some type names are followed by four references and then a value array. Geometry-specific symbols can supply additional instance slots. The trim visibility rule is specific to the tested English library variants.
- A placement can insert ff ff ff ff 40 0d before the transform. Finding this extra header enabled decoding of railing supports. An extra 04 80 08 00 header in cached face records moves the frame data to offset 304 relative to the face ID.
- ac 0f identifies a tested stair assembly and c7 0f its run. The assembly supplies rise, tread depth, riser count and levels. The run type supplies tread and riser thickness. The reader approximates straight flights rising along positive X, paired supports and simple rectangular rails. Rotated flights, landings, multiple runs and other stair types need separate tests.
- 27 06 and 1a 06 can contain counted XYZ polygons for energy analysis. The viewer separates these surfaces from physical objects. The planar fill may miss internal openings and split surfaces.

See [building comparisons](../examples/buildings/README.md) for reproduction and coverage scripts.

## Additional project records

Positive partition IDs can occur outside the element table. The reader retains these candidates and marks them with outside_element_table in model.json. Some may be historical. A matching indexed revision takes priority. Project definitions (520c), instance text overrides and two symbol name prefixes extend the typed value tables. Validate by owner ID, parameter ID, storage, name and raw value.

For recognized wall and family instance records the fd02 anchor has signed 64-bit phase references at offsets 46 and 54. On walls the next reference after a resolved wall type can identify the top level. Door rough dimensions use a double 16 bytes before the parameter ID when separated by an invalid element reference. Finish and frame material use counted UTF-16 strings. The effective wall height can differ from the API unconnected height, so inspect mismatches in builtins.csv.

Wall cache reconstruction filters unlinked edges. A shared circular edge can identify a toroidal bend at a cylinder seam. Incomplete loops and unsupported surfaces can still produce gaps. Check coverage.csv before relying on any mesh.

## Ruled wall panels and stairs

The 1507 record with a wall category can use a 103 cache containing two Hermite patches. The observed layout has two samples per station. Each sample stores twelve doubles for position, two derivatives and the mixed derivative. The adjacent knot vectors specify the parameter intervals. For two compatible patches, revit_records/geometry/ruled.py evaluates the boundary curves with the actual knot spacing, adds the sample locations from all four longitudinal edges and connects the corresponding sections. This assumes a ruled cross section. Arbitrary trimmed freeform surfaces remain unsupported.

The ac0f stair links an e90f type and child records. On some c70f runs and b10f landings an independent set of single-sided 04020800 edges describes finish profiles. The inclined risers use the nosing length, rise and tread thickness. The reader checks the geometry against stored bounds. A decoded stair record can have child meshes without a mesh for the parent assembly.

## Identity and quantities

For the observed history layout, 17-byte entries are indexed in reverse by the creation generation from the element table. A little-endian GUID and the hexadecimal element ID give the unique ID. The IFC identifier uses the standard 64-character alphabet after combining the GUID and numeric ID. Custom IFC overrides may differ.

For straight walls with equally sized parallel faces separated by the expected width, estimated_net_area_ft2 and estimated_volume_ft3 are geometric estimates. Revit schedules can use different join and opening rules. The built-in comparison checks these estimates separately by field with an absolute tolerance of 0.00001 in internal units. The top surface of a floor and its structural core can be at different elevations.

## Family construction records

The offline RFA report includes family_structure.json. The HTML embeds these records in the expandable Family structure section. It can identify a current association. A detached parameter with no association record and a parameter that was never linked can look identical.

* In the observed 750e layout, the last frame contains the origin and two directions. The four limits before the frame define the extents. Evaluate the first axis at both limits with the second coordinate fixed at its lower limit to recover the bubble and free ends. Filter dependent internal records using the owner field.
* Straight reference lines use ba03 records with category -2000083. The line can appear inside the record, away from the trailing bytes.
* The owning af07 record contains typed parameter arrays. Resolve each key against the corresponding family definition. Template types whose names contain only spaces can be absent from PartAtom.
* In the tested 9006 and c507 layouts, a family parameter ID and a target parameter ID are adjacent. The containing element is the owner. The association reader checks both IDs and a trailing marker. Validate unfamiliar families before relying on the result.
* Formula roots use the 7002 and 7708 tags. Repeated breadth-first node sequences encode operators, functions, parameter references and typed literals. The decoder requires a consistent expression across the active and named types. It supports a subset of arithmetic, comparisons, if and or. Unknown expressions may be flagged without a decoded formula. Values in the Revit UI can be rounded relative to internal length literals. The reader does not evaluate arbitrary expressions or rebuild a live constraint solver.

## Project surface caches and reference traces

For the tested Revit 2026 project, join the class prefix from group 0 kind 102 to the category and bounding box in kind 101 by element ID. The following pairs identify candidates for the project-coordinate surface decoder.

| Prefix | Category ID | Candidate |
|---|---:|---|
| a811 | -2000181 | Wall sweep |
| 8310 | -2001392 | Slab edge |
| da0f | -2000123 | Stair support |
| 2306 | -2008185 | Analytical space |
| 8b04 | -2000269 | Part |
| eb02 | -2000038 | Ceiling |
| 0c0d | -2000035 | Footprint roof |
| c80e | -2000160 or -2003600 | Room or space |

Preserve existing geometry when present. Reject a cache if any recovered vertex falls outside the recorded box by more than 0.1 mm. This containment check can still admit partial surfaces. Comparing all six extrema and total triangle area against the C# export provides additional checks, but does not establish identical topology.

In RFA reports, the WebGL reference layer draws the segment joining each decoded pair of endpoints. Plane traces indicate position and direction only. They are excluded from physical geometry counts.

## Directed mullion edges and analytical openings

On the tested 2026 curtain wall mullions, the E4 82 08 00 edge marker applies to the **first** adjacent face ID. Keep the shared edge when reconstructing the second face. Omit a planar end cap perpendicular to local Z only when every validated edge in its rim marks that cap as the first face. Applying this rule symmetrically incorrectly removed replacement cuts on six trimmed members. Other categories use the standard surface decoder.

An analytical surface (27 06) has a counted UTF-16 label following its XYZ loop, then a 32-bit opening count and signed 64-bit opening IDs. Resolve these against 1A 06 opening records. Project the coplanar loops into the host plane and use even-odd fill. Keep the openings as separate selectable elements. An opening touching two host edges still differs from the reference triangulation in one test case.

The Snowdon architectural comparison went from 10,002 to 10,684 matches out of 12,266 reference elements with triangles. All 1,425 mullions and 3,040 of 3,041 analytical surfaces passed the comparison. The check measures extrema within 0.1 mm and total triangle area within 1%. It does not validate topology, individual materials or full view visibility.

## Indexed meshes and bent tubes

In the tested 2026 type caches (group 0, kind 103, prefix 9E 08), some meshes have no paired surface edges. Search for 02 followed by 15 zero bytes, then read a little-endian uint32 triangle count, 12 bytes per triangle, a uint32 vertex count and that many float32 XYZ triples in feet. The triangle count repeats before zero-based uint16 index triples. Validate the repeated count, coordinates, indices and instance bounds before using a mesh. Some records contain multiple meshes.

The C# fine-detail reference includes light distribution geometry. In WebGL, **Light distribution** toggles the indexed portion of lighting fixtures separately from their physical surfaces. The default hides that portion. OBJ and the geometry audit include both. The category heuristic may misclassify other embedded meshes.

For bent furniture tubes, resolve torus radii and axial offsets from adjacent cylinder seams before traversing the complete edge list. Sample between the stored trim curves for oblique cuts. For plumbing rims, two section rings can determine the circular profile. Validate both against the adjoining faces. Unsupported spline surfaces can leave gaps even when the complete object bounds match.

### Placement studies

Run the following in a separate pyRevit batch instance after building the [C# exporter](../native/README.md). Set REVIT_INPUT to a local 2026 architectural sample and choose a new output directory.

~~~powershell
$env:REVIT_FIXTURES = "$PWD\fixtures\placement"
pyrevit run "$PWD\tools\revit\generate_placements.py" --revit=2026
foreach ($name in "Furniture","Lights","Plumbing") {
    python reader.py "fixtures/placement/$name.rvt" "output/study/$name"
    python -m tools.validation.project_coverage "output/study/$name" "fixtures/placement/$name.jsonl"
}
~~~

The generator loads editable families into three new projects, places pairs with different rotations and assigns instance comments. Check each local log for families that could not be placed. The studies reuse families from the source project, so they test placement changes within that library. Keep the projects and exported data local.

## Native RFA shapes and type formulas

In tested 2026 family documents, join group-zero class records to kind 103 face caches by ID. The observed class prefixes are 6E 08 for free forms, EE 04 for DirectShape, BC 07 for combined geometry and 90 06 for extrusions. Require agreement with the recorded 3D bounds. For family subcategories, E1 02 records store a counted list of references followed by a UTF-16 label.

Extrusions can be intermediate operands. An owner reference 24 bytes after the element ID pointing to DE 05, or reciprocal references between the extrusion and a cached combination, indicate construction geometry in these samples. Exclude these from the independent solids. Visibility and void handling remain experimental.

Formula roots include numeric literals (0C 0B), text literals (01 10) and the unary function opcode 13 for logical negation. Repeated numeric literal queues end in double and counted specification pairs. The reader checks the copies and retains raw values. Display precision may differ from Revit.

Older RFA layouts with an unsupported table or no decoded records can still offer an embedded PartAtom catalog. The catalog view is labeled explicitly and does not reconstruct 3D geometry.

## Tapered faces, combination operands and formula trees

Some RFA frames carry an axis followed by a reference ending in 8B 07. For a straight taper, both radius and axial displacement are affine in meridian distance. Derive their slopes from the adjacent planar faces, check the unit tangent and validate each shared sample within 0.05 mm. Join the sampled boundaries directly to avoid interpolating past a flat edge. Bent round sections can also be fitted from opposing semicircular ends.

In the observed BC 07 combination layout, three counted arrays of 64-bit IDs begin at offset 111. Members of the third list that also occur in the second can have separately exported meshes. Check the reciprocal reference and expose these under **Construction operands**. The C# comparison includes them even when the physical view hides them. This is a layout hypothesis and can include extra construction forms.

Formula queues can start with parameter references (61 0C), grouping nodes (6A 0C) or unary negation (1A 11). The reader renders nested arithmetic, comparisons, logical operations, angles and selected functions. It checks repeated copies before emitting an expression. It does not evaluate formulas or solve constraints.

### Family symbol solids and free-form surfaces

A counted sequence of six-byte face references (32-bit face ID, tag EF 06) can follow 04 C0 08 00 or E4 C0 08 00. In the observed family symbol caches the latter marks hidden variants. Suppress only entire connected components whose face IDs are all explicitly hidden and have no visible reference.

Some rectangular Hermite patches store a counted grid of 96-byte records followed by two counted knot vectors. Each record contains position, two first derivatives, and a mixed derivative. Tensor-product cubic interpolation uses the actual parameter intervals. Other ruled strips can be recovered when paired end rails differ by a single translation verified at every sample. Repeated meridian descriptors can supply radii for a closed torus. These reconstructions approximate tessellation. They do not establish equivalence to the original solid topology.

A direct formula reference can be repeated once per type plus one default copy with constraint rows after the last copy. Decode only unambiguous repeated references with a validated suffix. Literal lengths retain stored precision, which can differ from rounded display text.

### Family built-ins and trimmed surfaces

The RFA reader writes `builtin_values.csv` with an owner ID, negative parameter ID, English label and raw value. This is a partial extraction. Category and design option IDs come from element metadata. Instance and type IFC GUIDs are derived from history. Material records can carry counted strings and optional descriptors before their fractional transparency, smoothness, color and shininess fields. An unresolved stored level can be inherited, so a missing reference alone does not establish a level.

Run `python -m tools.validation.audit_family_builtins OUTPUT REFERENCE.jsonl` after reading a family. This writes `builtin_coverage.csv` by API class and built-in ID. It counts populated C# values, including zero and empty strings, using the same owner and parameter IDs. Null slots are excluded. This measures coverage of reference values. It does not measure extra predictions or establish support for all IDs. Frequently repeated material records can dominate the aggregate.

For some family symbols the ordered 7D 08 and 8B 07 references identify trailing meridian arcs and lines. Adjacent face samples constrain the reconstructed surfaces. Sparse spherical poles can close at a single point in XYZ. Some rectangular ruled patches have two dissimilar rails. Interpolate between corresponding parameters only after checking all four boundary edges. Subdivision of a sampled curved trim can otherwise introduce new extrema. For out-of-bounds free forms the reader retries with straight chords between the original trim samples.

### Nested family placements and visible variants

Some configurable symbols store several alternatives in the same surface cache. In the tested RFA files the counted 04 C0 lists identify active face IDs, while 04 80 lists can include other choices. When a symbol has more active solids than recovered groups or carries alternatives, the reader retries individual patches from the selected lists. For mixed representations, 04 C2 lists can accompany indexed triangles with float normals and double-precision coordinates. The reader checks the vertex and triangle counts, normal lengths and index bounds. A1 08 curve references can provide elliptical rails or revolved profiles.

The viewer reports the number of active surface patches drawn after this retry. Independent indexed triangles contribute to the displayed area. A partial patch count is a reason to check the original geometry, even when the bounds and total area agree. Append `#element-123` to a standalone viewer URL to isolate element 123.

### Family validation against Revit 2026

The offline reader and the C# Fine export produced the same 7,694 mesh IDs across 232 family files. The check requires a difference below 0.1 mm on all six bounds and at most 1% on total triangle area. It does not verify topology or individual triangle correspondence.

| Check | Matched | Compared |
| --- | ---: | ---: |
| Mesh bounds and area | 7,688 | 7,694 |
| Instance origins within 0.001 mm | 664 | 664 |
| Custom parameter values | 70,600 | 70,600 |
| Family type values | 45,385 | 45,385 |
| Populated built-in values | 8,421,351 | 8,538,005 |
| Populated built-in values outside the Material class | 1,566,803 | 1,683,430 |

The tube mesher retains the saved trim polygons and varies the spacing of interior rows with the bend radius and chord length. Closed rings use the starting angle of their referenced arcs. A split end profile can include an extra short edge at a cut corner. Coarse spherical halves use two interior points and shared meridian samples. The six remaining differences involve four oblique bends and two nested instances. Their maximum deviations across the six bounds are about 0.41 mm and 0.50 mm respectively. Separately, the reader flags 17 instances with incomplete surface patches, even where the comparison passes. The family structure comparison also matched 6,756 parameter definitions, 574 formulas and 854 associations.

The built-in audit compares owner ID, parameter ID and internal value. Repeated materials account for most of the observations. Of 374 distinct built-in IDs, 127 have at least one match and 100 match every populated occurrence. The reader leaves 116,654 values unresolved, including 116,627 outside the Material class. Common gaps include sheet references, view dependency, saved positions and assembly codes. Counts describe the populated slots in these files. The audit does not count extra fields that have no populated API counterpart.

The family reader follows style references to font, graphics and pen records. It reads the stored text height in feet and shows millimetres in the browser. A dimension type reference can be zero. The decoder accepts it only when the target record has the dimension style tag. English system family names and view labels are derived from record classes and enumerations. Two additional test copies exercised changes to fonts, colors, line styles, reference planes and view settings. Their C# probes are separate from the library totals.

For materials, the glow flag follows shininess. The IFC export mode is an optional integer before the counted name. A validated material block without that slot uses the default mode. The viewer reports these settings as properties. For free forms, a counted face list locates the shape handles flag before optional material associations. View records reference their graphical proxies and share a subset of the same fields. Internal browser views can expose a scale value while the view scale itself is unassigned.

## Project information in RVT files

The reader writes `project_info.json` and embeds it in the WebGL report. Select **Project information** to search and export it. The panel opens automatically for projects without renderable geometry. Reports can include client names, addresses, authors and coordinates. Review them before sharing.

- BasicFileInfo provides the format and build. The ProjectInformation ZIP contains an Atom entry. Selected type 102 records supply keyed project fields, phases, revisions, plan views, sheets and viewports. Sheet links require both endpoints to resolve.
- Stored project locations point to site records. The inverse rigid transform gives the east, north and elevation offsets in millimetres. Locations can include internal records. The reader does not identify the active location.
- Materials include display properties. Graphics styles include category IDs and projection/cut modes. Library records include named definitions and line pattern segments. Schedule names do not describe the schedule contents.

### Reproducing the comparison

Build the native extractor and set REVIT_FIXTURES to a new, empty directory. Run `pyrevit run tools/revit/generate_project_info.py --revit=2026`. For each of Blank, Harbour and North, run `python reader.py <fixtures>/<name>.rvt <reports>/<name>`. Then run `python -m tools.validation.validate_project_info <fixtures> <reports>`. Only the validator reads the C# exports.

The three metric Revit 2026 examples cover a blank project and two variations with a wall, a plan on a sheet, a revision and changed project and site properties. The checks compare selected values by element ID. They do not measure total coverage. Layouts are version-sensitive. Missing entries may indicate unsupported records. Sheet rendering, arbitrary view types, annotations and complete graphics overrides remain outside this report.

### Project built-ins and type links

The Revit 2026 project reader exports `project_builtins.csv`. Each row identifies the owning element or type, signed parameter ID, English label, storage, internal value and display value. The viewer separates instance values from shared type values and also exposes records without a mesh. Lengths use millimetres and angles use degrees. Display conversions are independent of project formatting.

The observed layouts include counted UTF-16 text after a parameter ID, host offsets stored as doubles before an ID, and typed family value arrays. The direct decoders require a recognized record class and an owner ID in the header. Type arrays exclude instance defaults. An explicitly empty text slot clears earlier text for that key. Positive definition IDs remain in the custom parameter tables.

Run `python -m tools.validation.audit_project_builtins <report-folder> <reference.jsonl> [probe.jsonl ...]` to write `builtin_checks.csv`. The optional files are C# `WriteProbe` exports for IDs missing from a collector export. The audit compares owner scope, parameter ID, name, storage and internal value. It also checks whether placed elements point to the expected type. It reports absent reference data separately.

On the Snowdon Towers architectural sample, 12,663 values across 85 parameter IDs and 3,421 type links matched the C# exports. The 39 smaller projects contributed 2,198 values and 436 links. These counts measure the emitted fields only. Other parameters, units and record layouts can still be missing.

## Project unit formats and view settings

The [settings experiments](../examples/settings/README.md) vary the inputs in 16 Revit 2026 projects. The decoder reads RVT payloads independently of C#.

- Type 102 tag 1e11 has a format count at offset 105. Each row has three length-prefixed UTF-16LE Forge identifiers for quantity, symbol and unit followed by 18 bytes including a double accuracy and flags. The final 16 bytes include decimal and grouping preferences. Accuracy is in display units. The reported rounding code was zero throughout these probes. Alternative rounding modes remain unverified.
- For plan tag 7804 and 3D tag 6504, the end of the name is the reference point. The template ID is at +206 and the template flag at +235. The 6d11 block before the name records excluded parameter IDs. The reader links templates to assigned views by ID.
- The view graphics payload contains consecutive category maps for projection and cut lines, foreground and background fills, visibility flags, halftone, transparency and hidden categories. The start differs between plans and 3D views. Unsupported layouts can omit the visibility object. An absent override represents the default within a decoded map.
- Project information displays the stored settings. The preview combines supported category, filter and individual settings. Linked models, disciplines and phases remain incomplete. Complete template-controlled parameter lists, sections, elevations and rendering overrides need separate experiments.

## Filter definitions and per-view graphics

The [filter probes](../examples/filters/README.md) use type 102 payloads. Tag 620c stores category IDs and a breadth-first parameter filter tree. Tag 2a0f contains a named selection of IDs. A filter definition can be reused across multiple views. The order, enabled flag, visibility flag and style belong to the view.

The graphics header maps element IDs to a shared override table. The sparse style descriptors precede the rendering options in the tested layouts. Their typed values occur at the end of the record. The hidden element list precedes the hidden category list. Unknown rule types and unsupported graphics layouts can leave incomplete results. Missing parameter values propagate as unknown through inverse predicates.

The offline report evaluates Mark, Comments and wall base offset on supported candidates. The viewer combines explicit hiding with category visibility and enabled filters. For overlapping styles the preview gives individual overrides priority, then earlier filters, then categories. Projection colors can act as a fallback surface tint. Halftone and transparency are approximations, with translucent objects sorted by center. The viewer does not replicate view range, material shading, cut patterns, joins or Revit line rendering. Matching a C# collector inventory does not validate these visual effects.
