"""Build native networks and installed content in a fresh Revit document."""

import sys, os

sys.path.insert(0, os.path.dirname(__file__))
import generate_systems as core
from generate_systems import D, E, S, lib, step, p, rect, seq, save

app = core.app = __revit__.Application

doc = core.doc = app.NewProjectDocument(
    os.environ.get(
        "SYSTEMS_TEMPLATE",
        r"C:\ProgramData\Autodesk\RVT 2026\Templates\English\Default-Multi-Discipline_Metric.rte",
    )
)
files = {}
for path, dirs, names in os.walk(lib):
    for name in names:
        if name.endswith(".rfa"):
            files.setdefault(name[:-4], os.path.join(path, name))


def symbol(name):
    if not any(
        t.Family.Name == name
        for t in D.FilteredElementCollector(doc).OfClass(D.FamilySymbol)
    ):
        doc.LoadFamily(files[name])
    t = next(
        t
        for t in D.FilteredElementCollector(doc).OfClass(D.FamilySymbol)
        if t.Family.Name == name
    )
    t.Activate()
    return t


def place(name, at):
    t = symbol(name)
    if t.Family.FamilyPlacementType == D.FamilyPlacementType.OneLevelBasedHosted:
        wall = D.Wall.Create(
            doc, D.Line.CreateBound(at - p(2300, 0), at + p(2300, 0)), level.Id, False
        )
        doc.Regenerate()
        return doc.Create.NewFamilyInstance(
            at, t, wall, level, S.StructuralType.NonStructural
        )
    return doc.Create.NewFamilyInstance(at, t, level, S.StructuralType.NonStructural)


def room(x, y, w, h):
    for line in rect(x, y, w, h):
        D.Wall.Create(doc, line, level.Id, False)
    doc.Regenerate()
    return doc.Create.NewSpace(
        level, D.UV((x + w / 2.0) / 304.8, (y + h / 2.0) / 304.8)
    )


def zone(spaces):
    z = doc.Create.NewZone(level, doc.Phases[doc.Phases.Size - 1])
    group = core.M.SpaceSet()
    for s in spaces:
        group.Insert(s)
    z.AddSpaces(group)
    return z


def circuit(i):
    loads = [
        place("M_Duplex Receptacle", p(j * 1700, 11000 + i * 3400, 400))
        for j in range(i + 1)
    ]
    doc.Regenerate()
    return E.ElectricalSystem.Create(
        doc,
        seq(D.ElementId, [s.Id for s in loads]),
        E.ElectricalSystemType.PowerCircuit,
    )


try:
    level = step("Level", lambda: D.Level.Create(doc, 0))
    spaces = [
        step("Space", lambda: room(i * 6500, 0, 4100 + i * 500, 3200 + i * 400))
        for i in range(3)
    ]
    for members in [spaces[:1], spaces[1:]]:
        step("Zone", lambda: zone(members))
    typ = next(
        t.Id
        for t in D.FilteredElementCollector(doc).OfClass(E.ConduitType)
        if "without" in t.FamilyName
    )
    for i in range(3):
        step(
            "Run",
            lambda: E.Conduit.Create(
                doc,
                typ,
                p(0, 6000 + i * 1000, 800),
                p(4200 + i * 900, 6000 + i * 1100, 800 + 400 * i),
                level.Id,
            ),
        )
    circuits = [step("Circuit", lambda: circuit(i)) for i in range(3)]
    distribution = {
        x.get_Parameter(D.BuiltInParameter.SYMBOL_NAME_PARAM).AsString(): x
        for x in D.FilteredElementCollector(doc).OfClass(E.DistributionSysType)
    }

    def assign(node, key, name):
        data = node.GetAnalyticalPropertyData()
        target = distribution[name]
        try:
            setattr(data, key, target.Id)
        except TypeError:
            setattr(data, key, target)

    nodes = []
    for key in ["PowerSource", "Bus", "TransferSwitch", "Transformer", "Bus"]:
        current = step(
            key,
            lambda: E.ElectricalAnalyticalNode.Create(
                doc,
                getattr(E.ElectricalAnalyticalNodeType, key),
                "Supply " + str(len(nodes) + 1),
            ),
        )
        step(
            "Supply voltage",
            lambda: assign(
                current,
                "DistributionSystem",
                "120/208 Wye" if len(nodes) == 4 else "480/277 Wye",
            ),
        )
        if key == "Transformer":
            step(
                "Secondary",
                lambda: assign(current, "SecondaryDistributionSystem", "120/208 Wye"),
            )
        if nodes:
            step("Feed", lambda: current.ConnectToUpstreamNode(nodes[-1].Id))
        nodes.append(current)
    M = core.M
    equipment = step("Equipment", lambda: M.ZoneEquipment.Create(doc, "North wing"))
    air = step(
        "Air",
        lambda: M.MEPAnalyticalSystem.Create(
            doc, M.AnalyticalSystemDomain.AirSystem, "Outdoor air"
        ),
    )
    water = step(
        "Water",
        lambda: M.MEPAnalyticalSystem.Create(
            doc, M.AnalyticalSystemDomain.WaterLoop, "Heating"
        ),
    )
    step(
        "Air link",
        lambda: setattr(equipment.GetZoneEquipmentData(), "AirSystemId", air.Id),
    )
    step(
        "Heat link",
        lambda: setattr(equipment.GetZoneEquipmentData(), "HotWaterLoopId", water.Id),
    )
    from System.Collections.Generic import HashSet

    loadset = step(
        "Load bank", lambda: E.ElectricalAnalyticalLoadSet.Create(doc, "Duty loads")
    )
    for j in range(2):
        load = step(
            "Load",
            lambda: E.ElectricalAnalyticalNode.Create(
                doc, E.ElectricalAnalyticalNodeType.EquipmentLoad, "Motor " + str(j + 1)
            ),
        )
        step(
            "Group load",
            lambda: setattr(load.GetAnalyticalPropertyData(), "LoadSet", loadset.Id),
        )

    from Autodesk.Revit.DB import Plumbing as P

    def pumps(name, x):
        members = HashSet[D.ElementId]()
        connectors = D.ConnectorSet()
        for j in range(2):
            pump = place("M_" + name, p(x, 20000 + j * 1500))
            members.Add(pump.Id)
            doc.Regenerate()
            for item in [pump, pump.Symbol]:
                field = item.get_Parameter(
                    D.BuiltInParameter.MEP_EQUIPMENT_CLASSIFICATION
                )
                if field and not field.IsReadOnly:
                    field.Set(int(M.EquipmentClassification.Pump))
            doc.Regenerate()
            cs = [
                c
                for c in pump.MEPModel.ConnectorManager.Connectors
                if c.Domain == D.Domain.DomainPiping
            ]
            core.log([name, [str(c.PipeSystemType) for c in cs]])
            connectors.Insert(
                next(
                    (c for c in cs if str(c.PipeSystemType) == "SupplyHydronic"), cs[0]
                )
            )
        doc.Regenerate()
        typ = next(
            t
            for t in D.FilteredElementCollector(doc).OfClass(P.PipingSystemType)
            if t.SystemClassification == D.MEPSystemClassification.SupplyHydronic
        )
        system = P.PipingSystem.Create(doc, typ.Id)
        system.Add(connectors)
        doc.Regenerate()
        return M.MechanicalEquipmentSet.Create(
            doc, core.first(M.MechanicalEquipmentSetType), members
        )

    for k, name in enumerate(
        [
            "Inline Pump",
            "Inline Pump - Circulator",
            "Centrifugal Pump - Horizontal",
            "End Suction Pump - Close Coupled",
            "Pump - Base Mounted",
        ]
    ):
        step(name, lambda: pumps(name, 5000 * k))
    save(doc, "Networks")
    if not os.environ.get("NETWORKS_ONLY"):
        names = [
            "Table-Round",
            "Table-End",
            "Chair-Desk",
            "Bench-Locker Room",
            "Counter Top-Island",
            "Furniture_System-Work_Surface-Corner_Wedge",
            "Furniture_System-Work_Surface-Round_End",
            "Water Heater",
            "Sink - Mop",
            "Washing Machine",
            "Sink - Corner Floor",
            "Table Lamp - Standard",
            "Floor Lamp - Hemispheric",
            "Sconce Light - Flat Round",
            "Bollard 2",
            "Parking Space",
            "Fire Hydrant",
            "Utility Pole",
            "Planter",
            "Bike Stand",
            "Sprinkler",
            "Smoke Detector",
            "Fire Hose Cabinet",
            "Single Carrel",
            "Undercounter_Refrigerator",
            "Freezer",
            "Square Return Register",
            "Round Supply Diffuser",
            "Air Conditioner-Outside Unit",
            "Boiler",
            "Furnace",
            "Radiator-Hydronic Baseboard",
            "Duct Smoke Detector",
            "Water Flow Indicator",
            "Footing-Rectangular",
            "Door-Overhead-Sectional",
            "Door-Overhead-Rolling",
            "Rectangular Column",
            "Round Column",
            "Timber-Column",
            "Ethernet Switch",
            "Fire Alarm Control Panel",
            "Electrical Panel",
            "Round Union",
            "Cap - Generic",
            "Window-Square Opening",
            "Channel Union",
            "Conduit Coupling - Steel",
            "Supply Diffuser",
            "Supply Diffuser - Rectangular Face Round Neck",
            "Data Outlet",
            "Telephone Outlet",
            "Nurse Call Zone Light",
            "Electric Lock",
            "Low Voltage Sensor Power Pack",
            "Switch",
            "Amplifier",
            "Intercom",
            "Junction Boxes - Telephone",
            "Speaker - Square",
            "Lighting Switches",
            "200F Heat Detector",
            "Fire Alarm Horn - Wall Mounted",
            "Water Heater - Tankless",
            "Sewage Pump - Horizontal Discharge",
            "Sprinkler - Horizontal Sidewall",
            "Alarm Pressure Switch",
            "Hose Reel Cabinet - Surface Mounted",
            "Lighting and Appliance Panelboard - 208V MCB - Surface",
            "Dry Type Transformer - 480-208Y120 - NEMA Type 3R",
            "Studio Light",
            "Ceiling Light - Linear Box",
            "Pendant Light - Linear - 1 Lamp",
            "Wall Pack Light - Exterior",
            "Ceiling Occupancy Sensor - Low Voltage",
            "Push Button - Switch",
            "Duct Heat Detector",
            "Return Register - Rectangular - Floor Mounted",
            "TV - Square",
            "Roof Drain",
            "Drinking Fountain - Recessed",
            "Whirlpool Spa",
            "Shower Stall with Seat - Rectangular",
            "Emergency Eye Wash",
            "Exhaust Ventilator - Downblast",
            "Grease Hood - Exhaust Only - Island",
            "Economizer Module",
        ]
        for j, name in enumerate(names):
            step(
                name,
                lambda: place("M_" + name, p((j % 8) * 8500, 28000 + (j // 8) * 9000)),
            )
        save(doc, "Content")
finally:
    doc.Close(False)
