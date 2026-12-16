Select the film and exclude unwanted regions
============================================

Choose a selection tool
-----------------------

Use the icon row under **Selection** to choose a tool. Hover over an icon to
see its name. Press :kbd:`Home` to centre the image and fit it to the viewport.

.. list-table:: Selection tools
   :header-rows: 1
   :widths: 25 75

   * - Tool
     - What to do
   * - **Point**
     - Click a representative film pixel to preview a connected colour match.
   * - **Rectangle ROI** or **Ellipse ROI**
     - Drag over a representative patch of the film to sample its colours.
       The match can extend beyond the sampled region of interest (ROI).
   * - **Polygon**
     - Click around the film boundary. Click the first vertex again or press
       :kbd:`C` to preview the available pixels inside the outline. This tool
       selects by geometry alone. Press :kbd:`Esc` to cancel an open outline.
   * - **Flood fill**
     - Click an unselected pixel to add the connected space up to the image
       edges or pixels in a trial, included region or excluded region.
   * - **Brush**
     - Drag to paint a new trial or add to the current trial.
   * - **Eraser**
     - Drag to remove pixels from the current trial.

The amber overlay is the trial selection. For colour matching, every selected
pixel must satisfy the red, green, blue and greyscale ranges and be connected
to the seed through shared pixel edges. If you sample a rectangle or ellipse,
Stoner Image shows the unclaimed pixels in the sample histograms. It sets the
initial ranges after trimming up to 5% of pixels from each tail of each
channel and picks an eligible seed near the centre of the sampled shape.

.. _refining-colour-match:

Refine a colour match
---------------------

* Red, green, blue and greyscale curves share the same axes. Choose **R**,
  **G**, **B** or **K** to highlight that channel's band and show its seed marker.
  The other bands stay visible behind it as faint guides. Drag an edge of the
  active band to change one limit, or drag inside to move both.
  The cursor indicates whether the drag resizes or moves the band. Click the
  active button again to dim all four bands and disable dragging. The
  logarithmic count scale helps you spot small peaks.
* Press :kbd:`Ctrl+↑` or :kbd:`Ctrl+↓` to expand or shrink the band by one
  intensity level at each edge. Press :kbd:`Ctrl+←` or :kbd:`Ctrl+→` to move
  the band by one level without changing its width. The shortcuts act on
  the active channel, or on all four channels when none is active. Intensity
  values run from 0 to 255. A band can shrink to a single level, and a move
  stops at either end of the intensity axis.
* The readout just above the histogram's horizontal axis shows each band's
  inclusive bounds and number of matching levels. With **R** active, :kbd:`Ctrl+↑` changes
  **R 88–112 (25 levels)** to **R 87–113 (27 levels)**. Pressing :kbd:`Ctrl+→`
  then moves it to **R 88–114 (27 levels)**. Compare the readout with the
  amber preview as you adjust the match.
* Press :kbd:`F` or choose :menuselection:`Selection --> Fill holes` to add
  unclaimed pixels in holes that the trial completely encloses.
* Press :kbd:`+` to grow a colour-matched trial by one pixel along shared edges,
  or :kbd:`-` to shrink it. Adjusting a histogram band recalculates the colour
  match from the seed.
* If the film and the substrate have similar colours, see
  :doc:`display_adjustments` for a way to increase contrast before selecting.

Choose a circle in **Brush size** for **Brush** and **Eraser**. Hover over an
option to see its diameter in image pixels. The outline under the pointer
shows the stroke's extent at the current zoom. To retouch a committed region,
reopen it with **Point** first. Brush and eraser edits stay in place when you
change a colour-matched trial's histogram bands.

Commit or edit a region
-----------------------

Press :kbd:`Enter` to include the trial in **Accepted area**. The region turns
teal. Press :kbd:`Shift+Enter` to commit it as a purple exclusion, which is
useful for substrate or contamination. Both included and excluded pixels are
reserved, so a later colour match cannot grow through either kind of region.
Closing a polygon creates a trial. Use the same commit shortcuts to include
or exclude it. See :doc:`quickstart` for an example of both overlays.

Use **Point** to click a committed region and reopen it. For colour-matched
regions you can refine the histogram bands. Press :kbd:`Enter` or
:kbd:`Shift+Enter` to commit the edit, :kbd:`Esc` to cancel it, or :kbd:`Delete`
to remove the reopened region.
