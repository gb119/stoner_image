Separate similar colours
========================

If the film and substrate are hard to distinguish, try **Auto-colour correct**
before committing regions.

1. Make a trial selection containing both colours. A polygon around part of
   the film boundary can include pixels on both sides.
2. Click **Auto-colour correct**. Stoner Image uses the original pixels in the
   trial to stretch contrast in the red, green, blue and greyscale channels
   across the whole image. It keeps the trial mask and updates its ranges.
3. Cancel the trial with :kbd:`Esc` and use :doc:`selecting_regions` to measure
   the film on the corrected image.

Use **Display adjustments** to edit the transfer curve or move the sliders.

* **Tone** controls brightness and contrast.
* **Hue / Saturation** controls hue rotation and saturation.
* **Colour balance** controls the cyan–red, magenta–green and yellow–blue
  balances.
* **Curves** edits the transfer function for the displayed image.

On the **Curves** tab, choose **Value** to adjust all RGB channels or choose
**Red**, **Green** or **Blue** to adjust one channel. Click the plot to add a
control point, drag a point to change the mapping, or right-click an interior
point to remove it. The input and output axes run from zero to one, where one
is the maximum channel intensity. **Reset curve** restores the active channel's
diagonal.

.. figure:: _examples/walkthrough-curves-dark.png
   :alt: Dark-mode Stoner Image showing a Value curve above the diagonal and the adjusted microscope image.
   :width: 100%

   Raising a point on the **Value** curve brightens the corresponding
   intensities in all three channels. The image and histograms update as you
   edit the curve.

The sliders apply after automatic correction, followed by the shared Value
curve and then the individual channel curves. They recalculate an active
colour-matching trial using its current ranges. Regions you have already
committed retain their selected pixels. **Reset display** clears the curves,
sliders and automatic correction.

The preview, histograms, selections and plain image exports use the same
adjusted pixel values. A correction therefore changes the intensities used by
later colour matches and saved images.

During a live feed, focus a display adjustment to pause the camera on its
latest frame. The preview and histograms update as you edit this frame.
Move focus out of **Display adjustments** to resume capture with the new
settings.
