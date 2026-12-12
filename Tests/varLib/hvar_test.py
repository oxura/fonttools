from fontTools.fontBuilder import FontBuilder
from fontTools.misc.psCharStrings import T2CharString
from fontTools.ttLib import TTFont
from fontTools.ttLib.beyond64k import upper_tables
from fontTools.ttLib.tables.TupleVariation import TupleVariation
from fontTools.varLib.hvar import add_HVAR, add_VVAR
from fontTools.varLib.instancer import instantiateVariableFont
from fontTools.varLib.varStore import VarStoreInstancer
from io import BytesIO, StringIO
import os
import pytest


def test_roundtrip():
    CWD = os.path.abspath(os.path.dirname(__file__))
    DATADIR = os.path.join(CWD, "data")
    ttx_path = os.path.join(DATADIR, "MutatorSans_All_Variable.ttx")
    font = TTFont()
    font.importXML(ttx_path)

    HVAR1 = StringIO()
    font.saveXML(HVAR1, tables=["HVAR"])

    del font["HVAR"]
    add_HVAR(font)

    HVAR2 = StringIO()
    font.saveXML(HVAR2, tables=["HVAR"])

    assert HVAR1.getvalue() == HVAR2.getvalue()


def test_roundtrip_beyond64k_gvar():
    CWD = os.path.abspath(os.path.dirname(__file__))
    DATADIR = os.path.join(CWD, "data")
    ttx_path = os.path.join(DATADIR, "MutatorSans_All_Variable.ttx")
    font = TTFont()
    font.importXML(ttx_path)

    upper_tables(font)
    del font["HVAR"]
    add_HVAR(font)

    assert "GVAR" in font
    assert "gvar" not in font

    HVAR = StringIO()
    font.saveXML(HVAR, tables=["HVAR"])
    assert "<HVAR>" in HVAR.getvalue()


@pytest.mark.parametrize("with_vorg", [False, True])
def test_vertical_metrics(with_vorg):
    glyphs = [".notdef", "a", "b", "c"]
    fb = FontBuilder(1000, isTTF=False)
    fb.setupGlyphOrder(glyphs)
    fb.setupCharacterMap({ord(g): g for g in "abc"})
    fb.setupNameTable({})
    fb.setupFvar([("wght", 0, 0, 1, "Weight"), ("wdth", 0, 0, 1, "Width")], [])
    fb.setupHorizontalHeader()
    fb.setupHorizontalMetrics({g: (500, 0) for g in glyphs})
    fb.setupVerticalHeader()
    fb.setupVerticalMetrics({g: (1000, 850 if g == "b" else 800) for g in glyphs})
    if with_vorg:
        fb.setupVerticalOrigins({"b": 850}, defaultVerticalOrigin=800)
    fb.setupCFF2({g: T2CharString(program=[]) for g in glyphs})
    fb.setupPost()
    fb.setupOS2()

    # Keep the source phantom points until the CFF2 metrics are built.
    weight = {"wght": (0, 1, 1)}
    width = {"wdth": (0, 1, 1)}
    fb.setupGvar(
        {
            "a": [
                TupleVariation(weight, [(10, 0), (40, 0), (0, 40), (0, -20)]),
                TupleVariation(width, [None, None, (0, -10), None]),
            ],
            "b": [TupleVariation(weight, [None, None, (0, -20), (0, -20)])],
            "c": [TupleVariation(weight, [None, None, None, (0, 60)])],
        }
    )
    add_HVAR(fb.font)
    add_VVAR(fb.font)
    del fb.font["gvar"]

    data = BytesIO()
    fb.save(data)
    font = TTFont(data)
    location = {"wght": 0.5, "wdth": 1}
    vvar = font["VVAR"].table
    if with_vorg:
        assert font["VORG"].VOriginRecords == {"b": 850}
        store = VarStoreInstancer(vvar.VarStore, font["fvar"].axes, location)
        assert [store[vvar.VOrgMap.mapping[g]] for g in glyphs] == [0, 10, -10, 0]
    else:
        assert vvar.VOrgMap is None

    instance = instantiateVariableFont(font, location)
    assert [instance["hmtx"][g][0] for g in glyphs] == [500, 515, 500, 500]
    assert [instance["vmtx"][g][0] for g in glyphs] == [1000, 1020, 1000, 970]
    if with_vorg:
        assert [instance["VORG"][g] for g in glyphs] == [800, 810, 840, 800]
    else:
        assert "VORG" not in instance


def test_single_glyph_vertical_advance_without_vorg():
    fb = FontBuilder(1000)
    fb.setupGlyphOrder([".notdef"])
    fb.setupNameTable({})
    fb.setupFvar([("wght", 0, 0, 1, "Weight")], [])
    variation = TupleVariation({"wght": (0, 1, 1)}, [None, None, (0, 40), (0, -20)])
    fb.setupGvar({".notdef": [variation]})

    add_VVAR(fb.font)
    vvar = fb.font["VVAR"].table
    assert vvar.VOrgMap is None
    store = VarStoreInstancer(vvar.VarStore, fb.font["fvar"].axes, {"wght": 1})
    index = vvar.AdvHeightMap.mapping[".notdef"] if vvar.AdvHeightMap else 0
    assert store[index] == 60
