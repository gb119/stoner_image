Annotate an image
=================

Open a saved image or capture a still frame, then :doc:`calibrate the image <calibration>`.
Use the **Annotations** toolbar below **Selection**, or choose
the same tools from the **Annotate** menu. Hover over a toolbar icon to see its
name.

.. figure:: _examples/annotated-microscope.png
   :alt: Microscope image with an offset dimension across the film and a labelled 1 mm scale bar beside it.
   :width: 100%

   The extension lines show where the film width was measured. The offset
   dimension shows about 3.73 mm, with a 1 mm scale bar to the left.

Measure a distance
------------------

1. Choose **Add Dimension** and click the two ends of the feature.
2. Press :kbd:`Enter` to place the dimension line on the measured endpoints.
   To offset it, move the pointer to either side of the feature and click a
   third time. The dimension line stays parallel to the feature, and extension
   lines connect it to the measured endpoints.

The label shows the distance between the first two clicks. You can add several
dimensions to the same image. Press :kbd:`Esc` to cancel a placement.

Add a scale bar
---------------

1. Choose **Add Scale Bar** and enter a physical length in the current unit.
2. Set **Bar thickness** in source image pixels. Leave **Show length on the
   image** selected to add the length label.
3. Choose **Place Bar**, move the preview to the desired position and click
   the image. The horizontal bar is sized using the current calibration.

Remove or restyle annotations
-----------------------------

Choose **Remove Annotation**, then click near the annotation's line, bar or
label. Stoner Image removes the closest annotation and returns to selection.
Press :kbd:`Esc` to cancel removal. Use :menuselection:`Annotate --> Remove Last
Annotation` to remove the most recently placed annotation.

In :menuselection:`Edit --> Preferences`, the **Colours** tab sets the colours
for trial, accepted and excluded selections, and for annotations. The
**Annotations** tab sets the label font and size. The size is in source image
pixels. **Automatic** sizes the label from the image dimensions.

.. figure:: _examples/annotation-colours.png
   :alt: Preferences Colours tab with swatches for trial, accepted and excluded selections and annotations.

   Choose any swatch to open its colour picker.

Placed annotations stay anchored to the image pixels. If you change the
calibration or length unit, the labels update to describe the marked distances.
If you clear calibration, the labels show pixel distances. Use
:menuselection:`File --> Save image as PNG` to save the markings as opaque
pixels at the source resolution. See :doc:`saving_images` for how annotations
and selected areas are recorded in the PNG.
