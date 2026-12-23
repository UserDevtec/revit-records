using System;
using System.IO;
using System.Linq;
using System.Text.Json;
using Autodesk.Revit.DB;

namespace RevitRecords;

public static class DetailReference
{
    static double[] Point(XYZ p) => new[] {p.X*304.8,p.Y*304.8,p.Z*304.8};
    static object Edge(Curve c) => new { kind=c.GetType().Name, a=Point(c.GetEndPoint(0)), b=Point(c.GetEndPoint(1)), mid=Point(c.Evaluate(.5,true)) };

    static object Region(Document doc, FilledRegion region)
    {
        var type = (FilledRegionType)doc.GetElement(region.GetTypeId());
        var pattern = doc.GetElement(type.ForegroundPatternId) as FillPatternElement;
        var color = type.ForegroundPatternColor;
        return new {
            loops=region.GetBoundaries().Select(loop=>loop.Select(Edge).ToArray()).ToArray(),
            pattern=pattern?.Name,
            color=color.IsValid ? $"#{color.Red:x2}{color.Green:x2}{color.Blue:x2}" : null,
            grids=pattern?.GetFillPattern().GetFillGrids().Select(g=>new {angle=g.Angle,spacing=g.Offset*304.8}).ToArray()
        };
    }

    public static void Write(Document doc, string path)
    {
        using var output = new StreamWriter(path);
        foreach (ViewDrafting v in new FilteredElementCollector(doc).OfClass(typeof(ViewDrafting)).Cast<ViewDrafting>().Where(v=>!v.IsTemplate))
        {
            output.WriteLine(JsonSerializer.Serialize(new {id=v.Id.Value,kind="ViewDrafting",name=v.Name,scale=v.Scale}));
            foreach (Element e in new FilteredElementCollector(doc).OwnedByView(v.Id))
            {
                object? value = e switch {
                    TextNote n => new {text=n.Text, at=Point(n.Coord), leaders=n.GetLeaders().Select(l=>new {end=Point(l.End),elbow=Point(l.Elbow)}).ToArray()},
                    FilledRegion r => Region(doc, r),
                    DetailCurve c => new {edge=Edge(c.GeometryCurve), style=c.LineStyle.Name},
                    Dimension d => new {mm=d.Value*304.8, label=d.ValueString, refs=d.References.Cast<Reference>().Select(x=>x.ElementId.Value).ToArray()},
                    _ => null
                };
                if (value!=null) output.WriteLine(JsonSerializer.Serialize(new {id=e.Id.Value,view=v.Id.Value,kind=e.GetType().Name,type=e.GetTypeId().Value,typeName=doc.GetElement(e.GetTypeId())?.Name,value}));
            }
        }
    }
}
