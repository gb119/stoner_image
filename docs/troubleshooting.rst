Troubleshooting
===============

The camera is missing or the preview is blank
----------------------------------------------

Check that the microscope appears as a video input in Windows. In
:menuselection:`Settings --> Privacy & security --> Camera`, check that camera
access is enabled for desktop apps. Close another application if it is using
the same camera, then reselect the device and start the live feed. You can also
save an image using the microscope software and open it in Stoner Image.

Scale or area is missing
------------------------

Capture a still frame first if you are viewing the live feed. Set **Scale** in
pixels per selected length unit or use :doc:`calibration` with a visible feature
of known length. Commit the region with :kbd:`Enter` to include it in the
displayed area.

The trial selection is empty or spills onto the substrate
---------------------------------------------------------

Click a representative film pixel or sample a patch with a rectangle or
ellipse. Activate each channel in turn and check that its seed marker lies
inside its band. If all bands are dim, choose a channel to enable dragging,
or use the Ctrl+arrow shortcuts to adjust all four bands together. See
:ref:`refining-colour-match` for the controls. For a weak colour boundary,
try :doc:`display_adjustments` or trace the film with **Polygon**.

The new font size did not apply
-------------------------------

Click **OK** in **Preferences** and restart the application to apply the
selected font size.

A network drive is missing from the file dialog
-----------------------------------------------

On Windows, the file dialogs use the drives available to the current Windows
session. Check the drive in File Explorer. If you know the share's UNC path, you
can enter it directly in the dialog, for example ``\\server\share``.
