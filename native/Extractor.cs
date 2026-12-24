using System;
using System.Collections.Generic;
using System.Linq;
using System.IO;
using Autodesk.Revit.DB;
using System.Text.Json;

namespace RevitRecords;

/// Read-only reference exporter. Call on the Revit API thread.
public static class Extractor
{
    static object? Membership(Element element)
    {
        try
        {
            if (element is Autodesk.Revit.DB.Mechanical.MechanicalEquipmentSet set)
                return new { equipment = set.GetMembers().Select(id => id.Value).ToArray() };
            if (element is Autodesk.Revit.DB.Electrical.ElectricalAnalyticalLoadSet loads)
                return new { loads = loads.GetLoadIds().Select(id => id.Value).ToArray() };
            if (element is Autodesk.Revit.DB.Electrical.ElectricalAnalyticalNode node)
                return new { upstream = node.GetUpstreamNodeIds().Select(id => id.Value).ToArray() };
            if (element is Autodesk.Revit.DB.Mechanical.ZoneEquipment equipment)
            {
                var data = equipment.GetZoneEquipmentData();
                return new { air = data.AirSystemId.Value, hot = data.HotWaterLoopId.Value, chilled = data.ChilledWaterLoopId.Value };
            }
            if (element is Autodesk.Revit.DB.Mechanical.Zone zone)
                return new { spaces = zone.Spaces.Cast<Autodesk.Revit.DB.Mechanical.Space>().Select(s => s.Id.Value).ToArray() };
            if (element is Autodesk.Revit.DB.Electrical.Conduit conduit)
                return new { run = conduit.RunId.Value };
            if (element is Autodesk.Revit.DB.Electrical.ElectricalSystem system)
            {
                double[][]? path = null;
                try { path = system.GetCircuitPath().Select(Point).ToArray(); }
                catch (Exception) { /* Unassigned circuits can have no computed path. */ }
                return new { members = system.Elements.Cast<Element>().Select(e => e.Id.Value).ToArray(),
                    panel = system.BaseEquipment?.Id.Value, path };
            }
        }
        catch (Exception ex) { return new { error = ex.Message }; }
        return null;
    }

    static double[] Point(XYZ v) => [v.X * 304.8, v.Y * 304.8, v.Z * 304.8];

    static object? Value(Parameter p) => !p.HasValue ? null : p.StorageType switch
    {
        StorageType.String => p.AsString(),
        StorageType.Integer => p.AsInteger(),
        StorageType.Double => p.AsDouble(),
        StorageType.ElementId => p.AsElementId().Value,
        _ => null
    };

    static object Triangles(Mesh mesh, long material)
    {
        var indices = new List<int[]>();
        for (int i = 0; i < mesh.NumTriangles; ++i)
        {
            var t = mesh.get_Triangle(i);
            indices.Add([(int)t.get_Index(0), (int)t.get_Index(1), (int)t.get_Index(2)]);
        }
        return new { kind = "mesh", material, vertices_mm = mesh.Vertices.Select(Point).ToArray(), indices };
    }

    static void Collect(GeometryElement geometry, List<object> parts, List<string> errors)
    {
        foreach (GeometryObject obj in geometry)
        {
            try
            {
                switch (obj)
                {
                    case GeometryInstance inst:
                        Collect(inst.GetInstanceGeometry(), parts, errors);
                        break;
                    case Solid solid:
                        foreach (Face face in solid.Faces)
                        {
                            try { parts.Add(Triangles(face.Triangulate(), face.MaterialElementId.Value)); }
                            catch (Exception ex) { errors.Add("face " + ex.Message); }
                        }
                        break;
                    case Mesh mesh:
                        parts.Add(Triangles(mesh, mesh.MaterialElementId.Value));
                        break;
                    case Curve c when c.IsBound:
                        parts.Add(new { kind = "curve", points_mm = c.Tessellate().Select(Point).ToArray() });
                        break;
                    case PolyLine line:
                        parts.Add(new { kind = "polyline", points_mm = line.GetCoordinates().Select(Point).ToArray() });
                        break;
                    case Autodesk.Revit.DB.Point p:
                        parts.Add(new { kind = "point", position_mm = Point(p.Coord) });
                        break;
                    default:
                        errors.Add("Unsupported geometry " + obj.GetType().Name);
                        break;
                }
            }
            catch (Exception ex) { errors.Add("geometry " + ex.Message); }
        }
    }

    static T? Optional<T>(Func<T> get) where T : struct
    {
        try { return get(); }
        catch (Autodesk.Revit.Exceptions.InvalidOperationException) { return null; }
        catch (System.InvalidOperationException) { return null; }
    }

    public static void WriteFamily(Document doc, string path)
    {
        if (!doc.IsFamilyDocument) throw new ArgumentException("Expected a family");
        var fm = doc.FamilyManager;
        var types = fm.Types.Cast<FamilyType>().ToList();
        var parameters = fm.Parameters.Cast<FamilyParameter>().Where(p => p.Id.Value > 0).Select(p => new {
            id = p.Id.Value, name = p.Definition.Name, instance = p.IsInstance, formula = p.Formula,
            shared = p.IsShared, guid = p.IsShared ? p.GUID.ToString("D") : null,
            data_type = p.Definition.GetDataType().TypeId, group = p.Definition.GetGroupTypeId().TypeId,
            reporting = p.IsReporting, user_modifiable = p.UserModifiable,
            visible = (p.Definition as InternalDefinition)?.Visible,
            hide_when_empty = (doc.GetElement(p.Id) as SharedParameterElement)?.ShouldHideWhenNoValue(),
            links = p.AssociatedParameters.Cast<Parameter>().Select(q => new { owner = q.Element.Id.Value, id = q.Id.Value }).ToArray(),
            values = types.Select(t => new { type = t.Name, value = !t.HasValue(p) ? null : p.StorageType switch {
                StorageType.String => (object?)t.AsString(p),
                StorageType.Integer => t.AsInteger(p),
                StorageType.Double => t.AsDouble(p),
                StorageType.ElementId => t.AsElementId(p)?.Value,
                _ => null
            }}).ToArray()
        }).ToArray();
        WriteDatums(doc, path, parameters);
    }

    public static void WriteDatums(Document doc, string path, object? parameters = null)
    {
        var planes = new FilteredElementCollector(doc).OfClass(typeof(ReferencePlane)).Cast<ReferencePlane>()
            .Select(r => new { id = r.Id.Value, name = r.Name, start = Point(r.BubbleEnd), end = Point(r.FreeEnd) }).ToArray();
        var lines = new FilteredElementCollector(doc).OfClass(typeof(CurveElement)).OfType<ModelCurve>()
            .Where(r => r.IsReferenceLine && r.GeometryCurve.IsBound)
            .Select(r => new { id = r.Id.Value, start = Point(r.GeometryCurve.GetEndPoint(0)), end = Point(r.GeometryCurve.GetEndPoint(1)) }).ToArray();
        var dimensions = new FilteredElementCollector(doc).OfClass(typeof(Dimension)).Cast<Dimension>()
            .Select(d => new {
                id = d.Id.Value, type_id = d.GetTypeId().Value,
                label_id = Optional(() => d.FamilyLabel?.Id.Value ?? -1),
                locked = Optional(() => d.IsLocked),
                value = d.Value,
                segments = d.Segments.Cast<DimensionSegment>().Select(s => new {
                    locked = Optional(() => s.IsLocked), value = s.Value
                }).ToArray(),
                references = d.References?.Cast<Reference>().Select(r => r.ElementId.Value).ToArray()
            }).ToArray();
        using var output = new FileStream(path, FileMode.CreateNew, FileAccess.Write);
        JsonSerializer.Serialize(output, new { parameters, planes, lines, dimensions });
    }

    static object? LocationOf(Element element)
    {
        if (element is Opening op && op.IsRectBoundary)
            return new { host = op.Host?.Id.Value, corners = op.BoundaryRect.Cast<XYZ>().Select(Point).ToArray() };
        if (element is FamilyInstance fi)
            return new { origin = Point(fi.GetTransform().Origin), host = fi.Host?.Id.Value, parent = fi.SuperComponent?.Id.Value,
                         children = fi.GetSubComponentIds().Select(e => e.Value).ToArray(), family = fi.Symbol.Family.Name };
        Curve? c = element is Grid g ? g.Curve : (element.Location as LocationCurve)?.Curve;
        if (c != null && c.IsBound)
            return new { start = Point(c.GetEndPoint(0)), end = Point(c.GetEndPoint(1)),
                         mid = Point(c.Evaluate(0.5,true)), length_mm = c.Length * 304.8,
                         center = c is Arc a ? Point(a.Center) : null,
                         radius_mm = c is Arc arc ? (double?)(arc.Radius * 304.8) : null };
        if (element.Location is LocationPoint pt) return new { origin = Point(pt.Point) };
        return null;
    }

    static object Describe(Element element, Options options)
    {
        var errors = new List<string>();
        var parameters = new List<object>();
        var geometry = new List<object>();
        foreach (Parameter p in element.Parameters)
        {
            try
            {
                parameters.Add(new {
                    id = p.Id.Value, name = p.Definition.Name, storage = p.StorageType.ToString(),
                    spec = p.Definition.GetDataType().TypeId, value = Value(p),
                    shared = p.IsShared ? p.GUID.ToString() : null
                });
            }
            catch (Exception ex) { errors.Add("parameter " + ex.Message); }
        }
        if (element is not ElementType)
        {
            try
            {
                var ge = element.get_Geometry(options);
                if (ge != null) Collect(ge, geometry, errors);
            }
            catch (Exception ex) { errors.Add("geometry " + ex.Message); }
        }
        object? location = null;
        try { location = LocationOf(element); }
        catch (Exception ex) { errors.Add("location " + ex.Message); }
        return new {
            location,
            id = element.Id.Value, uid = element.UniqueId, name = element.Name,
            category = element.Category?.Name, category_id = element.Category?.Id.Value,
            type_id = element.GetTypeId().Value, level_id = element.LevelId.Value,
            is_type = element is ElementType, api_class = element.GetType().Name,
            membership = Membership(element), parameters, geometry, errors
        };
    }

    public static void WriteSettings(Document doc, string path)
    {
        using var units = doc.GetUnits();
        var formats = UnitUtils.GetAllMeasurableSpecs().Select(spec => {
            using var f = units.GetFormatOptions(spec);
            return new {
                spec = spec.TypeId, unit = f.GetUnitTypeId().TypeId, accuracy = f.Accuracy,
                symbol = f.GetSymbolTypeId().TypeId, rounding = (int)f.RoundingMethod,
                zeros = f.SuppressTrailingZeros, grouping = f.UseDigitGrouping
            };
        }).ToArray();
        using var collector = new FilteredElementCollector(doc);
        var categories = new[] {BuiltInCategory.OST_Walls, BuiltInCategory.OST_Doors,
            BuiltInCategory.OST_Windows, BuiltInCategory.OST_Floors, BuiltInCategory.OST_Furniture};
        static string? RGB(Color c) => c.IsValid ? $"#{c.Red:x2}{c.Green:x2}{c.Blue:x2}" : null;
        using var styles = new FilteredElementCollector(doc);
        var all = styles.OfClass(typeof(GraphicsStyle)).Cast<GraphicsStyle>()
            .Select(g => g.GraphicsStyleCategory.Id).Distinct().ToArray();
        var views = collector.OfClass(typeof(View)).Cast<View>().Where(v => v is ViewPlan || v is View3D).Select(v => new {
            id = v.Id.Value, name = v.Name, template = v.IsTemplate, assigned = v.ViewTemplateId.Value,
            scale = v.Scale, detail = (int)v.DetailLevel,
            excluded = v.IsTemplate ? v.GetNonControlledTemplateParameterIds().Select(i => i.Value).ToArray() : null,
            hidden = all.Where(i => v.GetCategoryHidden(i)).Select(i => i.Value).ToArray(),
            categories = categories.Select(b => {
                var id = new ElementId(b);
                using var g = v.GetCategoryOverrides(id);
                return new { id = id.Value, hidden = v.GetCategoryHidden(id),
                    weight = g.ProjectionLineWeight, color = RGB(g.ProjectionLineColor),
                    cut_weight = g.CutLineWeight, cut_color = RGB(g.CutLineColor),
                    transparency = g.Transparency, halftone = g.Halftone,
                    pattern = g.ProjectionLinePatternId.Value, cut_pattern = g.CutLinePatternId.Value,
                    surface_fill = g.SurfaceForegroundPatternId.Value, surface_color = RGB(g.SurfaceForegroundPatternColor),
                    cut_fill = g.CutForegroundPatternId.Value, cut_fill_color = RGB(g.CutForegroundPatternColor),
                    surface_background = g.SurfaceBackgroundPatternId.Value, surface_background_color = RGB(g.SurfaceBackgroundPatternColor),
                    cut_background = g.CutBackgroundPatternId.Value, cut_background_color = RGB(g.CutBackgroundPatternColor),
                    surface_visible = g.IsSurfaceForegroundPatternVisible, cut_visible = g.IsCutForegroundPatternVisible,
                    surface_background_visible = g.IsSurfaceBackgroundPatternVisible, cut_background_visible = g.IsCutBackgroundPatternVisible
                };
            }).ToArray()
        }).ToArray();
        using var stream = new FileStream(path, FileMode.CreateNew, FileAccess.Write);
        JsonSerializer.Serialize(stream, new { formats, views, decimalSymbol = units.DecimalSymbol.ToString(),
            grouping = units.DigitGroupingSymbol.ToString(), groupAmount = units.DigitGroupingAmount.ToString() });
    }


    public static void WriteProject(Document document, string path)
    {
        if (document.IsFamilyDocument) throw new ArgumentException("Expected a project");
        var locations = document.ProjectLocations.Cast<ProjectLocation>().Select(loc =>
        {
            var site = loc.GetSiteLocation();
            var pos = loc.GetProjectPosition(XYZ.Zero);
            return new {
                id = loc.Id.Value, name = loc.Name, site = site.Id.Value,
                latitude = site.Latitude, longitude = site.Longitude, time_zone = site.TimeZone,
                east = pos.EastWest, north = pos.NorthSouth, elevation = pos.Elevation, angle = pos.Angle
            };
        }).ToArray();
        using var collector = new FilteredElementCollector(document);
        var views = collector.OfClass(typeof(View)).Cast<View>().Select(v => new {
            id = v.Id.Value, name = v.Name, scale = v.Scale, template = v.IsTemplate,
            level = v.GenLevel?.Id.Value, kind = v.ViewType.ToString(),
            placed = (v as ViewSheet)?.GetAllPlacedViews().Select(i=>i.Value).ToArray()
        }).ToArray();
        using var styles = new FilteredElementCollector(document);
        var graphics = styles.OfClass(typeof(GraphicsStyle)).Cast<GraphicsStyle>().Select(g => new {
            id = g.Id.Value, category = g.GraphicsStyleCategory.Id.Value, mode = g.GraphicsStyleType.ToString()
        }).ToArray();
        using var patterns = new FilteredElementCollector(document);
        var lines = patterns.OfClass(typeof(LinePatternElement)).Cast<LinePatternElement>().Select(p => new {
            id = p.Id.Value, segments = p.GetLinePattern().GetSegments().Select(s => new {
                kind = s.Type.ToString(), length = s.Length * 304.8
            }).ToArray()
        }).ToArray();
        using var stream = new FileStream(path, FileMode.CreateNew, FileAccess.Write);
        JsonSerializer.Serialize(stream, new { locations, views, graphics, lines, active = document.ActiveProjectLocation.Id.Value });
    }

    // Export independent mesh measurements without retaining every tessellation.
    public static void WritePreview(Document document, string path, string ids)
    {
        using var output = new StreamWriter(new FileStream(path, FileMode.CreateNew, FileAccess.Write));
        using var options = new Options { DetailLevel = ViewDetailLevel.Fine };
        foreach (var id in ids.Split(',', StringSplitOptions.RemoveEmptyEntries).Select(long.Parse))
        {
            var e = document.GetElement(new ElementId(id));
            if (e == null) { output.WriteLine(JsonSerializer.Serialize(new { id, missing = true })); continue; }
            try
            {
                var bounds = new double[6];
                double area = 0;
                bool initialized = false;
                void AddMesh(Mesh mesh)
                {
                    foreach (var p in mesh.Vertices)
                    {
                        var q = Point(p);
                        for (int j = 0; j < 3; j++)
                        {
                            bounds[j] = initialized ? Math.Min(bounds[j], q[j]) : q[j];
                            bounds[j+3] = initialized ? Math.Max(bounds[j+3], q[j]) : q[j];
                        }
                        initialized = true;
                    }
                    for (int j = 0; j < mesh.NumTriangles; j++)
                    {
                        var t = mesh.get_Triangle(j);
                        var a = t.get_Vertex(0);
                        area += (t.get_Vertex(1)-a).CrossProduct(t.get_Vertex(2)-a).GetLength() * (304.8*304.8/2);
                    }
                }
                void Visit(GeometryElement geometry)
                {
                    foreach (GeometryObject obj in geometry)
                    {
                        if (obj is GeometryInstance instance) Visit(instance.GetInstanceGeometry());
                        else if (obj is Solid solid) foreach (Face face in solid.Faces) AddMesh(face.Triangulate());
                        else if (obj is Mesh mesh) AddMesh(mesh);
                    }
                }
                var geo = e.get_Geometry(options);
                if (geo != null) Visit(geo);
                var data = new {
                    api_class = e.GetType().Name, type_id = e.GetTypeId().Value,
                    location = LocationOf(e), geometry = Array.Empty<int>(),
                    is_void = e is GenericForm form && !form.IsSolid,
                    metrics = area > 0 ? new { bounds, area } : null,
                    parameters = e.Parameters.Cast<Parameter>().Where(p => p.Id.Value == -1006205)
                        .Select(p => new { id = p.Id.Value, value = Value(p) }).ToArray()
                };
                output.WriteLine(JsonSerializer.Serialize(new { id, data }));
            }
            catch (Exception ex) { output.WriteLine(JsonSerializer.Serialize(new { id, error = ex.Message })); }
        }
    }

    public static void WriteProbe(Document document, string path, string ids)
    {
        using var output = new StreamWriter(new FileStream(path, FileMode.CreateNew, FileAccess.Write));
        using var options = new Options { DetailLevel = ViewDetailLevel.Fine };
        foreach (var id in ids.Split(',').Select(long.Parse))
        {
            var e = document.GetElement(new ElementId(id));
            if (e == null) { output.WriteLine(JsonSerializer.Serialize(new { id, missing = true })); continue; }
            try
            {
                var dependents = e.GetDependentElements(null).Select(k => k.Value).ToArray();
                var data = Describe(e, options);
                var system = e as MEPSystem;
                var members = system?.Elements.Cast<Element>().Select(x => x.Id.Value).ToArray();
                var equipment = system?.BaseEquipment?.Id.Value;
                output.WriteLine(JsonSerializer.Serialize(new { id, data, dependents, members, equipment }));
            }
            catch (Exception ex) { output.WriteLine(JsonSerializer.Serialize(new { id, error = ex.Message })); }
        }
    }


    public static void WriteAdditional(Document document, string path)
    {
        var rules = new List<object>();
        var clouds = new List<object>();
        foreach (var t in new FilteredElementCollector(document).OfClass(typeof(MEPCurveType)).Cast<MEPCurveType>())
        {
            if (t is not Autodesk.Revit.DB.Mechanical.DuctType && t is not Autodesk.Revit.DB.Plumbing.PipeType) continue;
            var manager = t.RoutingPreferenceManager;
            foreach (var group in Enum.GetValues<RoutingPreferenceRuleGroupType>())
            {
                if (group.ToString() == "Undefined") continue;
                for (int i = 0; i < manager.GetNumberOfRules(group); ++i)
                {
                    using var rule = manager.GetRule(group, i);
                    rules.Add(new { owner = t.Id.Value, group = group.ToString(), index = i, part = rule.MEPPartId.Value });
                }
            }
        }
        foreach (PointCloudInstance cloud in new FilteredElementCollector(document).OfClass(typeof(PointCloudInstance)))
        {
            var tr = cloud.GetTransform();
            clouds.Add(new { id = cloud.Id.Value, origin = Point(tr.Origin), scale = tr.Scale, type = cloud.GetTypeId().Value });
        }
        using var output = new FileStream(path, FileMode.CreateNew, FileAccess.Write);
        JsonSerializer.Serialize(output, new { rules, clouds });
    }


    public static void Write(Document document, string path) => WriteInView(document, path, null);

    public static void WriteInView(Document document, string path, View? view)
    {
        using var file = new StreamWriter(new FileStream(path, FileMode.CreateNew, FileAccess.Write));
        using var options = view == null ? new Options { DetailLevel = ViewDetailLevel.Fine } : new Options { View = view };
        foreach (bool types in new[] { false, true })
        {
            using var collector = new FilteredElementCollector(document);
            if (types) collector.WhereElementIsElementType();
            else collector.WhereElementIsNotElementType();
            foreach (Element e in collector)
            {
                string json;
                try { json = JsonSerializer.Serialize(Describe(e, options)); }
                catch (Exception ex) { json = JsonSerializer.Serialize(new { id = e.Id.Value, errors = new[] {ex.Message} }); }
                file.WriteLine(json);
            }
        }
    }
}
