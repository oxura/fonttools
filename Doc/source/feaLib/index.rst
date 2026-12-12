#############################################
feaLib: Read and write OpenType feature files
#############################################

.. currentmodule:: fontTools.feaLib

.. contents:: On this page:
    :local:

       
.. rubric:: Overview
   :heading-level: 2

fontTools' :mod:`.feaLib` allows for the creation and parsing of Adobe
Font Development Kit for OpenType feature (``.fea``) files. The syntax
of these files is described `here <https://adobe-type-tools.github.io/afdko/OpenTypeFeatureFileSpecification.html>`_.

``.fea`` files are primarily used for writing human-readable
definitions for the OpenType features stored in a font's ``GSUB`` and
``GPOS`` tables.

Supporting modules
------------------

feaLib contains modules for parsing and inspecting ``.fea`` files
as well as utilities for converting ``.fea`` rules into ``GSUB`` and
``GPOS`` tables and inserting them into fonts.
		   
 .. toctree::
    :maxdepth: 1

    parser
    ast

The :class:`fontTools.feaLib.parser.Parser` class can be used to parse files
into an abstract syntax tree, and from there the
:class:`fontTools.feaLib.builder.Builder` class can add features to an existing
font file. You can inspect the parsed syntax tree, walk the tree and do clever
things with it, and also generate your own feature files programmatically, by
using the classes in the :mod:`fontTools.feaLib.ast` module.



Named variable locations
------------------------

Use ``locationDef`` outside feature and lookup blocks to name a location
before using it in a variable scalar. For example::

    locationDef wght=900u @Black;
    feature kern {
        pos A V (-20 @Black:-60);
    } kern;

The bare adjustment applies at the default location. Axis coordinates use
user units by default (``u``), normalized units (``n``), or design units
(``d``). A trailing ``+`` or ``-`` shifts the normalized coordinate by one
F2Dot14 step.

Parsing and writing these locations does not require a font. To compile
design units, pass the font's :class:`~fontTools.designspaceLib.DesignSpaceDocument`
as ``designspace=`` to :func:`~fontTools.feaLib.builder.addOpenTypeFeatures`
or :func:`~fontTools.feaLib.builder.addOpenTypeFeaturesFromString`, or use
``fonttools feaLib --designspace PATH``. The font's ``fvar`` and ``avar``
tables alone cannot recover the design units.


fontTools.feaLib.builder
------------------------

.. currentmodule:: fontTools.feaLib.builder

.. automodule:: fontTools.feaLib.builder
   :members: addOpenTypeFeatures, addOpenTypeFeaturesFromString, Builder
   :undoc-members:


fontTools.feaLib.lookupDebugInfo
--------------------------------

.. currentmodule:: fontTools.feaLib.lookupDebugInfo

.. automodule:: fontTools.feaLib.lookupDebugInfo
   :members:
   :undoc-members:


fontTools.feaLib.error
----------------------

.. currentmodule:: fontTools.feaLib.error

.. automodule:: fontTools.feaLib.error
   :members:
   :undoc-members:
