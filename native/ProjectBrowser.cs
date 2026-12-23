using System.IO;
using System.Linq;
using System.Text.Json;
using Autodesk.Revit.DB;

namespace RevitRecords;

public static class ProjectBrowser
{
    static double[] XY(XYZ p) => new[]{304.8*p.X,304.8*p.Y};
    static object Schedule(ViewSchedule v)
    {
        var d=v.Definition;
        var body=v.GetTableData().GetSectionData(SectionType.Body);
        return new {
            category=d.CategoryId.Value,
            itemized=d.IsItemized,
            fields=d.GetFieldOrder().Select(id=>d.GetField(id)).Select(f=>new {
                id=f.FieldId.IntegerValue, parameter=f.ParameterId.Value, title=f.ColumnHeading,
                hidden=f.IsHidden, width=f.SheetColumnWidth*304.8
            }).ToArray(),
            sorting=d.GetSortGroupFields().Select(s=>new {field=s.FieldId.IntegerValue,order=s.SortOrder.ToString()}).ToArray(),
            rows=Enumerable.Range(body.FirstRowNumber,body.NumberOfRows).Select(r=>
                Enumerable.Range(body.FirstColumnNumber,body.NumberOfColumns).Select(c=>v.GetCellText(SectionType.Body,r,c)).ToArray()).ToArray()
        };
    }

    public static void WriteInventory(Document doc,string path)
    {
        using var output=new StreamWriter(path);
        foreach (var v in new FilteredElementCollector(doc).OfClass(typeof(View)).Cast<View>())
        {
            object? fields=null;
            if (v is ViewSchedule vs)
            {
                var d=vs.Definition;
                fields=d.GetFieldOrder().Select(id=>d.GetField(id)).Select(f=>new {
                    id=f.FieldId.IntegerValue, parameter=f.ParameterId.Value,title=f.ColumnHeading,hidden=f.IsHidden
                }).ToArray();
            }
            output.WriteLine(JsonSerializer.Serialize(new {id=v.Id.Value,name=v.Name,kind=v.ViewType.ToString(),template=v.IsTemplate,number=(v as ViewSheet)?.SheetNumber,fields}));
        }
    }

    public static void WritePlacements(Document doc,string path)
    {
        var ports=new FilteredElementCollector(doc).OfClass(typeof(Viewport)).Cast<Viewport>().Select(v=>new {
            id=v.Id.Value,sheet=v.SheetId.Value,view=v.ViewId.Value,number=v.get_Parameter(BuiltInParameter.VIEWPORT_DETAIL_NUMBER)?.AsString()
        }).ToArray();
        var tables=new FilteredElementCollector(doc).OfClass(typeof(ScheduleSheetInstance)).Cast<ScheduleSheetInstance>().Select(t=>new {
            id=t.Id.Value,sheet=t.OwnerViewId.Value,schedule=t.ScheduleId.Value,point=XY(t.Point)
        }).ToArray();
        File.WriteAllText(path,JsonSerializer.Serialize(new {ports,tables}));
    }

    public static void Write(Document doc,string path)
    {
        var views=new FilteredElementCollector(doc).OfClass(typeof(View)).Cast<View>().Select(v=>new {
            id=v.Id.Value,name=v.Name,kind=v.ViewType.ToString(),scale=v.Scale,template=v.IsTemplate,
            number=(v as ViewSheet)?.SheetNumber,
            schedule=v is ViewSchedule vs ? Schedule(vs):null
        }).ToArray();
        var ports=new FilteredElementCollector(doc).OfClass(typeof(Viewport)).Cast<Viewport>().Select(v=>new {
            id=v.Id.Value,sheet=v.SheetId.Value,view=v.ViewId.Value,center=XY(v.GetBoxCenter()),origin=v.HasViewportTransforms()?XY(v.GetProjectionToSheetTransform().Origin):null,number=v.get_Parameter(BuiltInParameter.VIEWPORT_DETAIL_NUMBER)?.AsString()
        }).ToArray();
        var tables=new FilteredElementCollector(doc).OfClass(typeof(ScheduleSheetInstance)).Cast<ScheduleSheetInstance>().Select(t=>new {
            id=t.Id.Value,sheet=t.OwnerViewId.Value,schedule=t.ScheduleId.Value,point=XY(t.Point)
        }).ToArray();
        File.WriteAllText(path,JsonSerializer.Serialize(new {views,ports,tables}));
    }
}
