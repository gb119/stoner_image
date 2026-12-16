Calibrate and read the projected area
=====================================

Set the image scale
-------------------

Open a saved image or capture a frame. Calibrate at the same magnification and
image size as the image you want to measure. If you resample an image or change
the magnification, use a scale that matches the resulting image.

Choose **Length unit** in :menuselection:`Edit --> Preferences` to use microns
(µm), millimetres (mm), centimetres (cm), metres (m) or kilometres (km).
Centimetres are the default. Changing the unit converts the current scale and
area immediately.

If you know the scale, enter it in **Calibration → Scale** in pixels per
selected unit. For example, 250 pixels spanning 0.50 cm give 500 px/cm, or
50 px/mm when millimetres are selected.

If the microscope reports the full field width, choose
:menuselection:`Calibrate --> Set Image Width` and enter that width in the
selected unit. The application divides the full image width in pixels by the
physical width to set the scale. Zooming the view has no effect on this scale.
For example, a 640-pixel image covering a 3.2 mm field gives 200 px/mm.

To use a known length visible in the image:

1. Choose :menuselection:`Calibrate --> From Linear Feature`.
2. Click the two ends of the feature, such as a scale bar or a marked division
   on a calibration target.
3. Enter the physical length in the selected unit and check the calculated
   scale. With the default centimetres, enter 0.10 cm for a 1 mm feature.
4. Click **OK** to apply the scale, or cancel to retain the previous value.

.. figure:: _examples/calibrating.png
   :alt: Linear feature calibration dialog with 0.8 cm entered as the known length.

   The plastic ruler beside the substrate has 1 mm ticks. Count the spaces
   between the marked ticks. Eight spaces span 8 mm, so enter **0.80 cm**.
   The example spans **1,632.78 px**, giving **2,040.97 px/cm**. Your result
   depends on where you click the ticks. Use a reference in the sample plane.

Read the result
---------------

**Accepted area** appears on the left between **Live camera** and
**Saved images**. It shows the included pixel count and, once calibrated, the
projected area in the square of the selected length unit. The area is the
included pixel count divided by the square of the scale. If 10,000 pixels are
included at 500 px/cm, the area is 0.04 cm², equivalent to 4 mm². A trial shown
in amber contributes to the total when you accept it. Regions committed as
exclusions do not contribute.

Once the image is calibrated, use :doc:`annotations` to mark distances and
add a scale bar.
