from fontTools.designspaceLib import DesignSpaceDocument
from fontTools.designspaceLib.split import splitVariableFonts
from fontTools.ttLib import TTFont, newTable
from fontTools.ttLib.tables._f_v_a_r import Axis
from fontTools.varLib.avar.build import build
from fontTools.varLib.avar.map import map as map_avar, main as map_main
from fontTools.varLib.errors import VarLibValidationError
from fontTools.varLib.models import VariationModel
from fontTools.varLib.avar.unbuild import _pruneLocations, mappings_from_avar, unbuild
from io import BytesIO, StringIO
from pathlib import Path
import os
import unittest
import pytest

TESTS = [
    (
        [
            {"wght": 1},
            {"wght": 0.5},
        ],
        [
            {"wght": 0.5},
        ],
        [
            {"wght": 0.5},
        ],
    ),
    (
        [
            {"wght": 1, "wdth": 1},
            {"wght": 0.5, "wdth": 1},
        ],
        [
            {"wght": 1, "wdth": 1},
        ],
        [
            {"wght": 1, "wdth": 1},
            {"wght": 0.5, "wdth": 1},
        ],
    ),
    (
        [
            {"wght": 1},
            {"wdth": 1},
            {"wght": 0.5, "wdth": 0.5},
        ],
        [
            {"wght": 0.5, "wdth": 0.5},
        ],
        [
            {"wght": 0.5, "wdth": 0.5},
        ],
    ),
]


@pytest.mark.parametrize("locations, poles, expected", TESTS)
def test_pruneLocations(locations, poles, expected):
    axisTags = set()
    for location in locations:
        axisTags.update(location.keys())
    axisTags = sorted(axisTags)

    locations = [{}] + locations

    pruned = _pruneLocations(locations, poles, axisTags)

    assert pruned == expected, (pruned, expected)


@pytest.mark.parametrize("locations, poles, expected", TESTS)
def test_roundtrip(locations, poles, expected):
    axisTags = set()
    for location in locations:
        axisTags.update(location.keys())
    axisTags = sorted(axisTags)

    locations = [{}] + locations
    expected = [{}] + expected

    model1 = VariationModel(locations, axisTags)
    model2 = VariationModel(expected, axisTags)

    for location in poles:
        i = model1.locations.index(location)
        support1 = model1.supports[i]

        i = model2.locations.index(location)
        support2 = model2.supports[i]

        assert support1 == support2, (support1, support2)


def test_mappings_from_avar():
    CWD = os.path.abspath(os.path.dirname(__file__))
    DATADIR = os.path.join(CWD, "..", "ttLib", "tables", "data")
    varfont_path = os.path.join(DATADIR, "Amstelvar-avar2.subset.ttf")
    font = TTFont(varfont_path)
    mappings = mappings_from_avar(font)

    assert len(mappings) == 2, mappings


def test_mappings_from_avar_without_avar_table():
    font = TTFont()
    font["fvar"] = newTable("fvar")
    font["fvar"].axes = []

    axis_maps, mappings = mappings_from_avar(font)

    assert axis_maps == {}
    assert mappings == []


def test_unbuild_falls_back_to_axis_tag_when_name_missing():
    font = TTFont()
    font["fvar"] = newTable("fvar")
    axis = Axis()
    axis.axisTag = "wght"
    axis.axisNameID = 999
    axis.minValue = 100
    axis.defaultValue = 400
    axis.maxValue = 900
    font["fvar"].axes = [axis]
    font["name"] = newTable("name")

    output = StringIO()
    unbuild(font, output)

    assert 'name="wght"' in output.getvalue()


def test_map_rejects_unknown_axis():
    font = TTFont()
    font["fvar"] = newTable("fvar")
    axis = Axis()
    axis.axisTag = "wght"
    axis.axisNameID = 256
    axis.minValue = 100
    axis.defaultValue = 400
    axis.maxValue = 900
    font["fvar"].axes = [axis]

    with pytest.raises(ValueError, match="Unknown axis tag"):
        map_avar(font, {"wdth": 100})


def test_map_main_rejects_malformed_coordinate(tmp_path):
    designspace = Path(tmp_path) / "Test.designspace"
    designspace.write_text(
        """\
<?xml version='1.0' encoding='UTF-8'?>
<designspace format="5.0">
  <axes>
    <axis tag="wght" name="Weight" minimum="100" maximum="900" default="400"/>
  </axes>
</designspace>
""",
        encoding="utf-8",
    )

    with pytest.raises(SystemExit, match="2"):
        map_main([str(designspace), "wght"])


def test_build_preserves_existing_name_table(tmp_path):
    designspace = Path(tmp_path) / "Test.designspace"
    designspace.write_text(
        """\
<?xml version='1.0' encoding='UTF-8'?>
<designspace format="5.0">
  <axes>
    <axis tag="wght" name="Weight" minimum="100" maximum="900" default="400"/>
  </axes>
</designspace>
""",
        encoding="utf-8",
    )

    font = TTFont()
    font["name"] = newTable("name")
    font["name"].setName("Existing Name", 320, 3, 1, 0x409)

    build(font, designspace)

    assert font["name"].getDebugName(320) == "Existing Name"


@pytest.mark.parametrize("low, high, step", [(10, 370, 1), (370, 10, -1)])
def test_build_adjacent_mapping_pin(low, high, step):
    # The width 70 is halfway between the mapped default and one endpoint.
    # Pin the next coordinate toward the default, even on a decreasing map.
    doc = DesignSpaceDocument.fromstring(f"""\
    <designspace format="5.1">
      <axes>
        <axis name="Weight" tag="wght" minimum="100" default="400" maximum="900"/>
        <axis name="Width" tag="wdth" minimum="50" default="100" maximum="200">
          <map input="50" output="{low}"/>
          <map input="100" output="130"/>
          <map input="200" output="{high}"/>
        </axis>
        <mappings>
          <mapping>
            <input>
              <dimension name="Weight" xvalue="900"/>
              <dimension name="Width" xvalue="70"/>
            </input>
            <output><dimension name="Width" xvalue="40"/></output>
          </mapping>
          <mapping>
            <input>
              <dimension name="Weight" xvalue="900"/>
              <dimension name="Width" xvalue="70" epsilon="{step}"/>
            </input>
            <output>
              <dimension name="Weight" xvalue="900"/>
              <dimension name="Width" xvalue="70" epsilon="{step}"/>
            </output>
          </mapping>
        </mappings>
      </axes>
    </designspace>""")
    _, subdoc = next(splitVariableFonts(doc))
    font = TTFont()
    build(font, subdoc)
    buf = BytesIO()
    font.save(buf)
    buf.seek(0)
    font = TTFont(buf)

    base = {"wght": 1, "wdth": -step * 0.5}
    pin = {"wght": 1, "wdth": base["wdth"] + step / 16384}
    assert font["avar"].renormalizeLocation(base, font) == {
        "wght": 1,
        "wdth": -step * 0.75,
    }
    assert font["avar"].renormalizeLocation(pin, font) == pin


def test_build_mapping_epsilon_outside_axis():
    doc = DesignSpaceDocument()
    doc.addAxisDescriptor(
        name="Width", tag="wdth", minimum=50, default=100, maximum=200
    )
    doc.addAxisMappingDescriptor(
        inputLocation={"Width": 200},
        outputLocation={"Width": 200},
        outputEpsilon={"Width": 1},
    )
    with pytest.raises(VarLibValidationError, match="epsilon"):
        build(TTFont(), doc)


def test_unbuild_escapes_axis_name_in_designspace():
    # Axis names come from the font's 'name' table (untrusted); unbuild writes
    # them into XML attribute values. A name containing markup must not be able
    # to break out of the attribute and inject elements into the designspace.
    from xml.etree import ElementTree

    font = TTFont()
    name = newTable("name")
    name.names = []
    hostile = 'W" /><!DOCTYPE x><axis tag="z'
    name.setName(hostile, 256, 3, 1, 0x409)
    font["name"] = name

    fvar = newTable("fvar")
    axis = Axis()
    axis.axisTag = "wght"
    axis.minValue, axis.defaultValue, axis.maxValue = 100, 400, 900
    axis.axisNameID = 256
    fvar.axes = [axis]
    font["fvar"] = fvar

    buf = StringIO()
    unbuild(font, f=buf)
    out = buf.getvalue()

    # No unescaped markup leaked through
    assert "<!DOCTYPE" not in out
    # Output is well-formed and the hostile string survives as a plain
    # attribute value on the single <axis> element
    root = ElementTree.fromstring(out)
    axes = root.findall(".//axis")
    assert len(axes) == 1
    assert axes[0].get("name") == hostile


def test_avarPlanner_main_returns_plan_exit_code(tmp_path):
    import subprocess
    import sys
    from fontTools.fontBuilder import FontBuilder
    from fontTools.varLib.avarPlanner import main as avarPlanner_main

    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder([".notdef"])
    fontfile = str(tmp_path / "Static.ttf")
    fb.font.save(fontfile)

    # "Not a variable font."
    assert avarPlanner_main([fontfile]) == 1

    result = subprocess.run(
        [sys.executable, "-m", "fontTools", "varLib.avarPlanner", fontfile]
    )
    assert result.returncode == 1
