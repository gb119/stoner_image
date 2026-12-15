Measure a practice film
=======================

This exercise uses a synthetic microscope image with an irregular film, a
slightly lighter substrate and a scale bar. You can complete it with a saved
image in Stoner Image.

1. :download:`Download the practice image <_examples/practice-film.png>` and
   open it with :menuselection:`File --> Open image`.
2. Set **Calibration → Scale** to **2000 px/cm**. The 1 mm bar in this image
   spans 200 pixels. To practise calibrating from the bar, use
   :menuselection:`Calibrate --> From Linear Feature`, click the centres of the
   two end ticks and enter **0.10 cm**. The exact result below uses the typed
   scale, as clicking the ticks may introduce a small difference.
3. Under **Selection → Tool**, choose **Point** and click near the centre of the
   darker irregular patch above the scale bar. The amber preview should cover
   the whole patch and show **69,588 px in preview**.
4. Press :kbd:`Enter` to accept the region. The patch turns teal and
   **Accepted area** shows **69,588 px** and **0.017397 cm²**.

.. figure:: _examples/practice-result.png
   :alt: Stoner Image showing the teal film, a scale of 2000 px/cm and an accepted area of 0.017397 cm².
   :width: 100%

   The accepted film on the synthetic practice image.

To practise refining the measurement, click the patch again with **Point**.
The accepted region opens for editing. Drag the edge of a shaded histogram
range and look at how the amber preview changes. Press :kbd:`Esc` to leave
the original accepted area in place, or use :doc:`selecting_regions` to commit
an edit or add another region.
