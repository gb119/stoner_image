Save or copy an image
=====================

Use :menuselection:`File --> Save image as PNG` after opening a saved image or
capturing a camera frame. This saves the adjusted image pixels at the source
resolution. On Windows, the standard Save dialog lets you browse local folders
and network drives available to your Windows session.

When the image has committed regions, the PNG alpha channel stores their status.
Included pixels are fully opaque, excluded pixels are 90% transparent, and
unselected pixels are 75% transparent. PNG stores the closest 8-bit alpha
values of 255, 26 and 64 respectively.

PNG text metadata records the included pixel count under
``SelectedPixels``. If the image is calibrated, it also records the scale in
px/cm under ``ScalePxPerCm`` and the included area in cm² under
``SelectedAreaCm2``.

* :menuselection:`Edit --> Copy Image` copies the adjusted pixels at the source
  resolution. You can also copy a frame while the live preview is running.
* :menuselection:`Edit --> Copy Image with Selection` also composites the
  visible region overlays onto the clipboard image. Use it when you want a
  visual record of the selected or excluded areas.
* :menuselection:`Edit --> Paste Image` opens a clipboard image as a new
  measurement source and resets display adjustments for that image.

Editable region boundaries and the active calibration are session state.
