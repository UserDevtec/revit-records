using System;
using System.IO;
using System.Linq;
using System.Text.Json;
using Autodesk.Revit.DB;

namespace RevitRecords;

/// Independent API reference for synthetic projects with walls and floors.
public static class ViewFilters
{
    static string? RGB(Color c) => c.IsValid ? $"#{c.Red:x2}{c.Green:x2}{c.Blue:x2}" : null;

    static object Style(OverrideGraphicSettings g) => new {
        weight = g.ProjectionLineWeight, color = RGB(g.ProjectionLineColor),
        cut_weight = g.CutLineWeight, cut_color = RGB(g.CutLineColor),
        transparency = g.Transparency, halftone = g.Halftone,
        surface_fill = g.SurfaceForegroundPatternId.Value,
        surface_color = RGB(g.SurfaceForegroundPatternColor),
        pattern = g.ProjectionLinePatternId.Value, cut_fill = g.CutForegroundPatternId.Value,
        cut_fill_color = RGB(g.CutForegroundPatternColor)
    };

    static object Rule(FilterRule r) => r switch {
        FilterInverseRule i => new { inverse = Rule(i.GetInnerRule()) },
        FilterStringRule s => new { parameter = r.GetRuleParameter().Value,
            op = s.GetEvaluator().GetType().Name, value = s.RuleString },
        FilterDoubleRule d => new { parameter = r.GetRuleParameter().Value,
            op = d.GetEvaluator().GetType().Name, value = d.RuleValue, epsilon = d.Epsilon },
        FilterIntegerRule i => new { parameter = r.GetRuleParameter().Value,
            op = i.GetEvaluator().GetType().Name, value = i.RuleValue },
        _ => throw new NotSupportedException(r.GetType().Name)
    };

    static object Tree(ElementFilter f) => f switch {
        ElementLogicalFilter l => new { op = l.GetType().Name, children = l.GetFilters().Select(Tree).ToArray() },
        ElementParameterFilter p => new { rules = p.GetRules().Select(Rule).ToArray() },
        _ => throw new NotSupportedException(f.GetType().Name)
    };

    public static void Write(Document doc, View view, string path)
    {
        using var collector = new FilteredElementCollector(doc);
        var objects = collector.WhereElementIsNotElementType().Where(e => e is Wall || e is Floor).ToArray();
        using var drawn = new FilteredElementCollector(doc, view.Id);
        var visible = drawn.WhereElementIsNotElementType().Where(e => e is Wall || e is Floor)
            .Select(e => e.Id.Value).OrderBy(i => i).ToArray();
        var filters = view.GetOrderedFilters().Select(id => {
            var f = doc.GetElement(id);
            var p = f as ParameterFilterElement;
            var s = f as SelectionFilterElement;
            var test = p?.GetElementFilter();
            return new {
                id = id.Value, name = f.Name, enabled = view.GetIsFilterEnabled(id),
                visible = view.GetFilterVisibility(id), style = Style(view.GetFilterOverrides(id)),
                categories = p?.GetCategories().Select(i => i.Value).OrderBy(i => i).ToArray(),
                tree = test == null ? null : Tree(test),
                matches = objects.Where(e => p != null
                    ? p.GetCategories().Contains(e.Category.Id) && (test == null || test.PassesFilter(e))
                    : s!.GetElementIds().Contains(e.Id)).Select(e => e.Id.Value).OrderBy(i => i).ToArray()
            };
        }).ToArray();
        var elements = objects.Select(e => new {
            id = e.Id.Value, hidden = e.IsHidden(view), style = Style(view.GetElementOverrides(e.Id))
        }).ToArray();
        using var file = new FileStream(path, FileMode.CreateNew, FileAccess.Write);
        JsonSerializer.Serialize(file, new { id = view.Id.Value, filters, elements, visible });
    }
}
