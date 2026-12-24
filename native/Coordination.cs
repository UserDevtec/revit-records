using System;
using System.IO;
using System.Linq;
using System.Text.Json;
using Autodesk.Revit.DB;

namespace RevitRecords;

public static class Coordination
{
    public static void Owners(string path)
    {
        var model = ModelPathUtils.ConvertUserVisiblePathToModelPath(path + ".rvt");
        var owners = WorksharingUtils.GetUserWorksetInfo(model).Select(w => new {id=w.Id.IntegerValue, owner=w.Owner}).ToArray();
        using var file = new FileStream(path+".owners.json", FileMode.CreateNew, FileAccess.Write);
        JsonSerializer.Serialize(file, owners);
    }

    public static void Write(Document doc, string path)
    {
        var sets = new FilteredWorksetCollector(doc).OfKind(WorksetKind.UserWorkset).ToArray();
        var worksets = sets.Select(w => new { id = w.Id.IntegerValue, name = w.Name,
            visible = w.IsVisibleByDefault }).ToArray();
        var views = new FilteredElementCollector(doc).OfClass(typeof(View3D)).Cast<View3D>()
            .Where(v => v.Name.StartsWith("Study ")).Select(v => new {
                id = v.Id.Value, name = v.Name,
                settings = sets.Select(w => new { id = w.Id.IntegerValue,
                    mode = v.GetWorksetVisibility(w.Id).ToString() }).ToArray(),
                walls = new FilteredElementCollector(doc,v.Id).OfClass(typeof(Wall)).ToElementIds().Select(i=>i.Value).ToArray()
            }).ToArray();
        var links = new FilteredElementCollector(doc).OfClass(typeof(RevitLinkType)).Cast<RevitLinkType>()
            .Select(t => new { id = t.Id.Value, map = t.GetPhaseMap().Select(k=> new { host = k.Key.Value, linked = k.Value.Value }).ToArray() }).ToArray();
        var walls = new FilteredElementCollector(doc).OfClass(typeof(Wall)).Cast<Wall>().Select(w => {
            var info = WorksharingUtils.GetWorksharingTooltipInfo(doc,w.Id);
            return new { id = w.Id.Value, owner = info.Owner, creator = info.Creator, last_editor = info.LastChangedBy };
        }).ToArray();
        var filters = new FilteredElementCollector(doc).OfClass(typeof(PhaseFilter)).Cast<PhaseFilter>()
            .Select(f=>new {id=f.Id.Value, existing=f.GetPhaseStatusPresentation(ElementOnPhaseStatus.Existing).ToString(),
                demolished=f.GetPhaseStatusPresentation(ElementOnPhaseStatus.Demolished).ToString(),
                temporary=f.GetPhaseStatusPresentation(ElementOnPhaseStatus.Temporary).ToString(),
                added=f.GetPhaseStatusPresentation(ElementOnPhaseStatus.New).ToString()}).ToArray();
        var graphics = new FilteredElementCollector(doc).OfClass(typeof(GraphicsStyle)).Cast<GraphicsStyle>()
            .Where(s => s.GraphicsStyleCategory != null && s.GraphicsStyleCategory.Id.Value >= -2000105 && s.GraphicsStyleCategory.Id.Value <= -2000102)
            .Select(s => {
                var c = s.GraphicsStyleCategory;
                var m = s.GraphicsStyleType;
                return new {id=s.Id.Value, category=c.Id.Value, mode=m.ToString(), material=c.Material?.Id.Value,
                    pattern=c.GetLinePatternId(m).Value, weight=c.GetLineWeight(m),
                    color=$"#{c.LineColor.Red:x2}{c.LineColor.Green:x2}{c.LineColor.Blue:x2}"};
            }).ToArray();
        var materials = new FilteredElementCollector(doc).OfClass(typeof(Material)).Cast<Material>()
            .Where(m=>m.Name.StartsWith("Phase-")).Select(m=>new {id=m.Id.Value, name=m.Name,
                color=$"#{m.Color.Red:x2}{m.Color.Green:x2}{m.Color.Blue:x2}"}).ToArray();
        using var file = new FileStream(path, FileMode.CreateNew, FileAccess.Write);
        JsonSerializer.Serialize(file, new {worksets, views, links, walls, filters, materials, graphics});
    }
}
