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

:doc:`Dimensions and scale bars <annotations>` are drawn onto the saved PNG at
source resolution. The annotation marks replace the RGB pixels they cover and
set their alpha to 255, including over excluded or unselected regions. The area
metadata still counts the underlying selected pixels.

PNG text metadata records the included pixel count under ``SelectedPixels``.
For a calibrated image, ``LengthUnit`` gives the selected unit symbol,
``ScalePxPerUnit`` gives the scale in pixels per unit, and ``SelectedArea``
gives the included area in that unit squared. The centimetre equivalents are
also stored under ``ScalePxPerCm`` and ``SelectedAreaCm2``.

* :menuselection:`Edit --> Copy Image` copies the adjusted pixels at the source
  resolution. You can also copy a frame while the live preview is running.
* :menuselection:`Edit --> Copy Image with Selection` also composites the
  visible region overlays onto the clipboard image. Use it when you want a
  visual record of the selected or excluded areas.
* :menuselection:`Edit --> Paste Image` opens a clipboard image as a new
  measurement source and resets display adjustments for that image.

Editable region boundaries, annotations and the active calibration are session state.
