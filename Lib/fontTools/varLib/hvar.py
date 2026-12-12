from fontTools.misc.cliTools import makeOutputFileName
from fontTools.ttLib import TTFont
from fontTools.varLib import HVAR_FIELDS, VVAR_FIELDS, _add_VHVAR
from functools import partial
import logging

log = logging.getLogger("fontTools.varLib.hvar")


def _get_advance_metrics(font, gvar, tableFields):
    # There's two ways we can go from here:
    # 1. For each glyph, at each master peak, compute the value of the
    #    advance width at that peak.  Then pass these all to a VariationModel
    #    builder to compute back the deltas.
    # 2. For each master peak, pull out the deltas of the advance width directly,
    #    and feed these to the VarStoreBuilder, forgoing the remodeling step.
    # We'll go with the second option, as it's simpler, faster, and more direct.
    vertical = tableFields == VVAR_FIELDS
    vhAdvanceDeltasAndSupports = {}
    vOrigDeltasAndSupports = {} if vertical and "VORG" in font else None
    axis = tableFields.phantomIndex
    first = -2 if vertical else -4
    for glyphName in font.getGlyphOrder():
        supports = []
        deltas = []
        originDeltas = [] if vOrigDeltasAndSupports is not None else None

        for tv in gvar.variations.get(glyphName, []):
            supports.append(tv.axes)
            # Phantom points are ordered left, right, top, bottom. Advance
            # height runs downwards (top - bottom), width rightwards.
            start = (tv.coordinates[first] or (0, 0))[axis]
            end = (tv.coordinates[first + 1] or (0, 0))[axis]
            deltas.append(start - end if vertical else end - start)
            if originDeltas is not None:
                # The top phantom moves the origin, even for glyphs that
                # inherit the default origin from VORG.
                originDeltas.append(start)

        vhAdvanceDeltasAndSupports[glyphName] = (deltas, supports)
        if originDeltas is not None:
            vOrigDeltasAndSupports[glyphName] = (originDeltas, supports)

    return vhAdvanceDeltasAndSupports, vOrigDeltasAndSupports


def _add_from_gvar(font, tableFields):
    # Check for the source before replacing existing metrics. CFF2 fonts
    # have no phantom points from which to recover their variations.
    gvar = font["GVAR"] if "GVAR" in font else font["gvar"]
    axisTags = [axis.axisTag for axis in font["fvar"].axes]
    if tableFields.tableTag in font:
        del font[tableFields.tableTag]
    getAdvanceMetrics = partial(_get_advance_metrics, font, gvar, tableFields)
    _add_VHVAR(font, axisTags, tableFields, getAdvanceMetrics)


def add_HVAR(font):
    _add_from_gvar(font, HVAR_FIELDS)


def add_VVAR(font):
    """Build VVAR from gvar, including origin deltas if VORG is present.

    When converting to CFF2, supply the default origins in VORG and call
    this before discarding gvar. TrueType outlines use phantom points directly.
    """
    _add_from_gvar(font, VVAR_FIELDS)


def main(args=None):
    """Build HVAR and, for fonts with vertical metrics, VVAR from gvar."""

    if args is None:
        import sys

        args = sys.argv[1:]

    from fontTools import configLogger
    import argparse

    parser = argparse.ArgumentParser(
        "fonttools varLib.hvar",
        description=main.__doc__,
    )
    parser.add_argument("font", metavar="varfont.ttf", help="Variable-font file.")
    parser.add_argument(
        "-o",
        "--output-file",
        type=str,
        help="Output font file name.",
    )

    options = parser.parse_args(args)

    configLogger(level="WARNING")

    font = TTFont(options.font)
    if not "fvar" in font:
        log.error("Not a variable font.")
        return 1
    if "gvar" not in font and "GVAR" not in font:
        log.error("Cannot rebuild metrics without a gvar table.")
        return 1

    add_HVAR(font)
    if "vmtx" in font or "VMTX" in font:
        add_VVAR(font)

    if options.output_file is None:
        outfile = makeOutputFileName(options.font, overWrite=True, suffix=".hvar")
    else:
        outfile = options.output_file
    if outfile:
        log.info("Saving %s", outfile)
        font.save(outfile)


if __name__ == "__main__":
    import sys

    sys.exit(main())
