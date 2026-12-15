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

Use the sliders under **Display adjustments** for manual control.

* **Tone** controls brightness and contrast.
* **Hue / Saturation** controls hue rotation and saturation.
* **Colour balance** controls the cyan–red, magenta–green and yellow–blue
  balances.

Manual sliders apply after automatic correction. They recalculate an active
colour-matching trial using its current ranges. Regions you have already
committed retain their selected pixels. **Reset display** clears the manual
adjustments and automatic correction.

The preview, histograms, selections and plain image exports use the same
adjusted pixel values. A correction therefore changes the intensities used by
later colour matches and saved images.
