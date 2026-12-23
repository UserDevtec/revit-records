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
            grids=pattern?.GetFillPattern().GetFillGrids().Select(g=>new {angle=g.Angle,spacing=g.Offset*304.8, shift=g.Shift*304.8, origin=new[]{g.Origin.U*304.8,g.Origin.V*304.8}, segments=g.GetSegments().Select(x=>x*304.8).ToArray()}).ToArray()
        };
    }

    static object Note(Document doc, TextNote n)
    {
        var t = doc.GetElement(n.GetTypeId());
        var f = n.GetFormattedText();
        var runs = Enumerable.Range(0,n.Text.TrimEnd('\r').Length).Select(i => {
            var range = new TextRange(i,1);
            return (f.GetBoldStatus(range)==FormatStatus.All ? 1:0)
                 + (f.GetItalicStatus(range)==FormatStatus.All ? 2:0)
                 + (f.GetUnderlineStatus(range)==FormatStatus.All ? 4:0);
        }).ToArray();
        return new {
            text=n.Text, at=Point(n.Coord), runs,
            font=t.get_Parameter(BuiltInParameter.TEXT_FONT).AsString(),
            height=t.get_Parameter(BuiltInParameter.TEXT_SIZE).AsDouble()*304.8,
            leaders=n.GetLeaders().Select(l=>new {end=Point(l.End),elbow=Point(l.Elbow)}).ToArray()
        };
    }

    static object Line(DetailCurve c)
    {
        var style=(GraphicsStyle)c.LineStyle;
        var category=style.GraphicsStyleCategory;
        return new {edge=Edge(c.GeometryCurve), style=style.Name, style_id=style.Id.Value,
            weight=category.GetLineWeight(GraphicsStyleType.Projection)};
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
                    TextNote n => Note(doc,n),
                    FilledRegion r => Region(doc, r),
                    DetailCurve c => Line(c),
                    Dimension d => new {automatic=d.Category.Id.Value==-2000261, locked=d.IsLocked, mm=d.Value*304.8, label=d.ValueString, refs=d.References.Cast<Reference>().Select(x=>x.ElementId.Value).ToArray()},
                    _ => null
                };
                if (value!=null) output.WriteLine(JsonSerializer.Serialize(new {id=e.Id.Value,view=v.Id.Value,kind=e.GetType().Name,type=e.GetTypeId().Value,typeName=doc.GetElement(e.GetTypeId())?.Name,value}));
            }
        }
    }
}
