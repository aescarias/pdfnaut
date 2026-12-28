pdfnaut
=======

.. warning::
   This library is currently in a very early stage of development. Expect bugs or issues.

pdfnaut aims to become a PDF processor for Python capable of reading and writing PDF documents.

pdfnaut provides high-level APIs for performing the following actions:

- Reading compressed & encrypted PDF documents (AES/ARC4, see note below).
- Inspecting PDF structure.
- Viewing and editing document metadata.
- Viewing and editing document outlines.
- Appending, inserting, and removing pages.
- Building PDFs from scratch.

Install
-------

``pdfnaut`` can be installed from PyPI. pdfnaut requires at least Python 3.10 or later.

.. tab-set::

    .. tab-item:: Linux/Mac

      .. code-block:: sh

         python3 -m pip install pdfnaut 

    .. tab-item:: Windows

      .. code-block:: sh

         python -m pip install pdfnaut

.. important:: 
   To use pdfnaut for reading encrypted or protected documents, you must also install a crypt provider as described in :ref:`standard security handler`.

Examples
--------

pdfnaut provides its core API via the :class:`~pdfnaut.document.PdfDocument` class which allows performing common actions within a PDF. For example, to access the content stream of the first page in the document, you can do as follows:

.. code-block:: python
   
   from pdfnaut import PdfDocument

   with PdfDocument("tests/docs/sample.pdf") as pdf:
      for operator in pdf.pages[0].content_stream:
         print(operator)

Reading document information from a PDF is also simple:

.. code-block:: python
   
   from pdfnaut import PdfDocument

   with PdfDocument("tests/docs/sample.pdf") as pdf:
      print(pdf.doc_info.title)
      print(pdf.doc_info.author)


.. toctree::
   :maxdepth: 2
   :caption: Links
   :hidden:

   Github <https://github.com/aescarias/pdfnaut>
   PyPI <https://pypi.org/project/pdfnaut>

.. toctree::
   :maxdepth: 2
   :caption: User Guides
   :hidden:

   guides/building-pdf
   guides/modifying-pdf-metadata
   guides/reading-pdf
   guides/viewer-preferences
   guides/working-with-outlines
   guides/working-with-pages
   guides/working-with-page-labels

.. toctree::
   :maxdepth: 2
   :caption: API Reference
   :hidden:

   reference/cos/lexer
   reference/cos/object_parser
   reference/cos/cstm_parser
   reference/cos/reader
   reference/cos/writer
   reference/cos/serializer
   reference/cos/objects
   reference/document
   reference/objects
   reference/page_list
   reference/common
   reference/filters
   reference/exceptions
   reference/standard_handler

.. toctree::
   :maxdepth: 2
   :caption: Internals
   :hidden:

   internals/dictmodels

Indices and tables
==================

* :ref:`genindex`
* :ref:`modindex`
* :ref:`search`
