Working with Outlines
=====================

Document outlines (often called bookmarks) provide a hierarchical navigation tree for a PDF. In pdfnaut, outlines are represented as a tree (:class:`.OutlineTree`) of :class:`.OutlineItem` nodes whose immediate sub-items live in an :class:`.OutlineList` exposed via ``children``.

.. note::

   Under the hood, PDF outlines link sibling items in a doubly-linked
   structure using ``Prev`` and ``Next`` entries, with ``First`` and
   ``Last`` pointers on the parent or outline dictionary. :class:`.OutlineList`
   manages these links and count updates automatically as you modify
   ``children``.

Inspecting an Existing Outline
------------------------------

Access the outline tree through :attr:`.PdfDocument.outline`. Because many PDFs do not define an outline, check for ``None`` before reading ``children``:

.. code-block:: python

   from pdfnaut import PdfDocument

   with PdfDocument("sample.pdf") as pdf:
       if pdf.outline is None:
           print("No outline found.")
       else:
           for item in pdf.outline.children:
               print(item.text, item.color, item.flags)

Each :class:`.OutlineItem` exposes:

- :attr:`.OutlineItem.text`: the bookmark label.
- :attr:`.OutlineItem.color` and :attr:`.OutlineItem.flags`: text color and style flags (such as bold and italic).
- :attr:`.OutlineItem.children`: an :class:`.OutlineList` of immediate child :class:`.OutlineItem` instances.
- :attr:`.OutlineItem.destination` and :attr:`.OutlineItem.action`: how the item navigates or acts when triggered.

.. note::
   Not all PDF viewers honor outline text colors and style flags. Even when written to the PDF, some applications render all outline items in a uniform default style.

Destinations and Actions
------------------------

An outline item can jump to a location in the document via a :class:`.Destination` (or a named destination string) or trigger an :class:`.Action` (such as opening a URI), or omit both when acting purely as a grouping item.

When creating an :class:`.OutlineItem`, pass the label text and an optional ``action_or_dest`` value (with optional ``flags`` and ``color`` passed as keyword arguments):

.. code-block:: python

   OutlineItem("Hello, world!", Destination.fit(page))

When reading an outline item, access :attr:`.OutlineItem.destination` or :attr:`.OutlineItem.action`. Because these properties are mutually exclusive in PDF, a conforming document specifies at most one -- neither, an action, or a destination -- never both.

.. warning::

   If a PDF contains both an action and a destination, how you resolve or handle the conflict is up to your application. Possible approaches include choosing a precedence order, ignoring conflicting entries, or validating against them.

   Assigning :attr:`.OutlineItem.action` or :attr:`.OutlineItem.destination` will clear the conflicting entry.

Expanding, Collapsing, and Traversing Outlines
----------------------------------------------

Outline branches can be expanded or collapsed using :meth:`.OutlineItem.open` and :meth:`.OutlineItem.close` (which act on an item that has children and update ancestor counts), or across an entire tree using :meth:`.OutlineTree.open` and :meth:`.OutlineTree.close` (which apply recursively to descendants). You can inspect visible descendant counts with :attr:`.OutlineItem.visible_items`.

To walk the full hierarchy -- including nested sub-items -- recurse through each item's ``children``:

.. code-block:: python

   def walk_outline(items, depth: int = 0) -> None:
       for item in items:
           indent = "  " * depth
           print(f"{indent}- {item.text} (visible_items={item.visible_items})")
           walk_outline(item.children, depth + 1)

   with PdfDocument("sample.pdf") as pdf:
       if pdf.outline is not None:
           for item in pdf.outline.children:
               if item.text == "Appendix":
                   item.close()

           walk_outline(pdf.outline.children)

Adding Outlines
---------------

Use :meth:`.OutlineList.append` or :meth:`.OutlineList.insert` on ``children`` to add top-level or nested items.

Assigning an :class:`.OutlineTree` to :attr:`.PdfDocument.outline` sets the catalog entry to that tree, so guard with ``if pdf.outline is None:`` when you want to avoid overwriting an existing outline:

.. code-block:: python

   from pdfnaut import PdfDocument
   from pdfnaut.objects import Destination, OutlineItem, OutlineTree

   with PdfDocument("sample.pdf") as pdf:
       if pdf.outline is None:
           pdf.outline = OutlineTree()

       item = OutlineItem(
           text="Hello, world!",
           action_or_dest=Destination.fit(pdf.pages[0]),
       )

       item.children.append(
           OutlineItem("Foo", Destination.fit(pdf.pages[1]))
       )
       item.children.append(
           OutlineItem("Bar", Destination.fit(pdf.pages[2]))
       )

       pdf.outline.children.append(item)
       pdf.save("sample-new.pdf")

Removing Outlines
-----------------

- **Remove a single item:** Call :meth:`.OutlineList.pop` or :meth:`.OutlineList.remove` on the relevant ``children`` list.
- **Remove all sub-items of an item:** Call :meth:`.OutlineList.clear` on ``item.children``.
- **Remove the entire outline tree:** Use ``del pdf.outline`` or assign ``pdf.outline = None`` on :attr:`.PdfDocument.outline`.
