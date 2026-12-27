Working with Outlines
=====================

Document outlines, also known as bookmarks, allow a user to navigate through the contents of a document. PDF outlines are represented as a hierarchy of outline items which include attributes such as text, color, and destination.

To access the document outline, you can use the :attr:`.PdfDocument.outline` property:

.. code-block:: python
    
    from pdfnaut import PdfDocument

    with PdfDocument("sample.pdf") as pdf:
        print(pdf.outline)

:attr:`.PdfDocument.outline` contains the document outline tree which has pointers to the first and last outline item. To get the sequence of outline items included in the document, use ``pdf.outline.children``.

Each child is an :class:`.OutlineItem` which includes the outline's text and style flags (bold and italic), the action it performs, as well as the immediate children of the item.

To get the outline's text, you can use :attr:`.OutlineItem.text`:

.. code-block:: python

    print(pdf.outline.children[0].text)  # Introduction

Similarly, the :attr:`.OutlineItem.color` and :attr:`.OutlineItem.flags` attributes can be used to retrieve the color of the outline text and the style flags applied to the outline text, respectively. 

When triggered, outline items may perform actions such as jumping to a section of the current document or linking to external media. PDF has two features that allow such behavior: actions and destinations. An outline item supports both types:

- the :attr:`.OutlineItem.destination` property contains a :class:`.Destination` object or a string pointing to a named destination.
- the :attr:`.OutlineItem.action` property contains an :class:`.Action` object.

An outline item should have either an action or a destination, but not both.

Adding outlines
---------------

To append or insert outlines to an outline tree or item, you can use the :meth:`.OutlineList.append` and :meth:`.OutlineList.insert` methods in the ``children`` property of the :class:`.OutlineTree` and :class:`.OutlineItem` classes.

.. code-block:: python

    item = OutlineItem(
        text="Hello, world!", 
        action_or_dest=Destination.fit(pdf.pages[0])
    )

    pdf.outline.children[0].append(item)

Outline items are represented using the :class:`.OutlineItem` class which takes multiple arguments, including the outline text and the action or destination. 

The destination is specified here as a :class:`.Destination` object. Destinations have 3 properties: the page to display, the location to jump to, and a zoom factor. These properties can be modified using the constructors provided in the :class:`.Destination` object (such as :meth:`.Destination.fit`).

.. important::
    Because each outline item tracks the document it is part of, to add an outline item as a child of another, the parent outline item must already be part of the outline tree. You may also explicitly set the PDF an outline item belongs to by providing the ``pdf`` parameter.

Once the outline item has a PDF attached to it, you can add outline items to it.

.. code-block:: python

    item = OutlineItem(
        text="Hello, world!", 
        action_or_dest=Destination.fit(pdf.pages[0])
    )
    pdf.outline.children[0].append(item)

    item.children.append(
        OutlineItem("Foo", Destination.fit(pdf.pages[1]))
    )
    item.children.append(
        OutlineItem("Bar", Destination.fit(pdf.pages[2]))
    )


Removing outlines
-----------------

To remove an outline item, you can use the :meth:`.OutlineList.pop` method. To remove all the children within an outline item, you can use the :meth:`.OutlineList.clear` method.

To remove the outline tree from the document, you can use the `del` operator on :attr:`.PdfDocument.outline`.
