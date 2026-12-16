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

To use a known length visible in the image:

1. Choose :menuselection:`Calibrate --> From Linear Feature`.
2. Click the two ends of the feature, such as a scale bar or a marked division
   on a calibration target.
3. Enter the physical length in the selected unit and check the calculated
   scale. With the default centimetres, enter 0.10 cm for a 1 mm feature.
4. Click **OK** to apply the scale, or cancel to retain the previous value.

.. figure:: _examples/calibrating.png
   :alt: Dark calibration dialog showing a known length of 0.8 cm between two ruler ticks.
   :width: 100%

   The plastic ruler beside the substrate has 1 mm ticks. Count the spaces
   between the marked ticks. Eight spaces span 8 mm, so enter **0.80 cm**.
   In this capture the marked length is **1,623.69 px**, giving a scale of
   **2,029.61 px/cm**. Use a ruler or reference in the sample plane.

Read the result
---------------

**Accepted area** shows the included pixel count and, once calibrated, the
projected area in the square of the selected length unit. The area is the
included pixel count divided by the square of the scale. If 10,000 pixels are
included at 500 px/cm, the area is 0.04 cm², equivalent to 4 mm². A trial shown
in amber contributes to the total when you accept it. Regions committed as
exclusions do not contribute.
