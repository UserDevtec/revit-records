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
            parameters, geometry, errors
        };
    }

    public static void Write(Document document, string path)
    {
        using var file = new StreamWriter(new FileStream(path, FileMode.CreateNew, FileAccess.Write));
        using var options = new Options { DetailLevel = ViewDetailLevel.Fine, IncludeNonVisibleObjects = false };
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
