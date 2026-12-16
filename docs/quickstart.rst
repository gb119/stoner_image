Measure a film from an image
============================

Work through the real microscope example, or use the synthetic practice
image below to check an exact pixel count. The examples use the default length
unit, centimetres, and the screenshots use the **Dark** theme. Both settings
are available in :menuselection:`Edit --> Preferences`.

Measure a real film
-------------------

1. :download:`Download the microscope image <_examples/microscope.png>` and
   open it with :menuselection:`File --> Open image`. The dark rectangle is
   the sample. The markings below it are 1 mm ticks on a plastic ruler placed
   next to the substrate.
2. Choose :menuselection:`Calibrate --> From Linear Feature`. Click the
   centres of two ruler ticks eight intervals apart and enter **0.80 cm**.
   See :doc:`calibration` for the example's calibration dialog.
3. In the **Selection** icon row, choose **Polygon**. Click around the narrow
   strip at the left of the sample. Click the first vertex again or press
   :kbd:`C` to close the outline, then press :kbd:`Shift+Enter` to commit it as
   a purple exclusion.

   .. figure:: _examples/excluded.png
      :alt: Purple overlay along the left edge of the sample, with the ruler below it.
      :width: 100%

      The purple strip is excluded from the area measurement.

4. Choose **Rectangle ROI** and drag over a representative patch of the film.
   Use the histogram bands to refine the connected colour match if needed.
   Press :kbd:`F` to fill enclosed holes in the trial. Use :kbd:`+` to dilate
   the trial over small gaps, then :kbd:`-` to bring the outer edge back in and
   smooth the boundary. Press :kbd:`Enter` to commit the trial.
5. Tidy the right edge with **Point** for remaining colour-matched patches and
   **Polygon** for areas that need a hand-drawn outline. Close each polygon
   with :kbd:`C` and press :kbd:`Enter` to add each trial. Read the included
   pixel count and calibrated area in **Accepted area**.

   .. figure:: _examples/fully_selected.png
      :alt: Teal overlay on the included film and purple overlay on the excluded strip.
      :width: 100%

      Only the teal pixels contribute to the projected area. Your result
      depends on where you place the vertices and calibration endpoints.

Check an exact area with the synthetic image
--------------------------------------------

The synthetic image has an irregular film, a slightly lighter substrate and a
scale bar.

1. :download:`Download the practice image <_examples/practice-film.png>` and
   open it with :menuselection:`File --> Open image`.
2. Set **Calibration → Scale** to **2000 px/cm**. The 1 mm bar in this image
   spans 200 pixels. To calibrate from the full image width, choose
   :menuselection:`Calibrate --> Set Image Width` and enter **0.32 cm** for
   the 640-pixel image. To practise calibrating from the bar, use
   :menuselection:`Calibrate --> From Linear Feature`, click the centres of the
   two end ticks and enter **0.10 cm**. The exact result below uses the typed
   scale, as clicking the ticks may introduce a small difference.
3. In the **Selection** icon row, choose **Point** and click near the centre of
   the darker irregular patch above the scale bar. The amber preview should
   cover the whole patch and show **69,588 px in preview**.
4. Press :kbd:`Enter` to accept the region. The patch turns teal and
   **Accepted area** shows **69,588 px** and **0.017397 cm²**.

.. figure:: _examples/practice-result.png
   :alt: Dark-mode Stoner Image showing the teal film, 2000 px/cm and an accepted area of 0.017397 cm².
   :width: 100%

   The accepted film on the synthetic practice image.

To practise refining the measurement, click the patch again with **Point**.
The accepted region opens for editing. Choose **R** above the histogram.
Press :kbd:`Ctrl+↑` to expand the red range.

.. figure:: _examples/practice-histogram.png
   :alt: Histogram with four intensity ranges and the numeric level readout just above the x-axis.
   :width: 100%

   The red range is active. The readout shows the inclusive bounds and the
   number of intensity levels in each range.

Press :kbd:`Ctrl+↓` to shrink the range again.
Watch the red bounds and level count just above the horizontal axis and the
amber preview on the image. Click **R** again to dim all four bands, then try
the same keys to adjust all channels together. Press :kbd:`Esc` to keep the
original accepted area. See :ref:`refining-colour-match` for the other ways to
adjust the bands.
