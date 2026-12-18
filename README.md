# Stoner Image

[![Tests][tests-badge]][tests-workflow]
[![Codacy Badge][codacy-badge]][codacy-dashboard]
[![Docs][docs-badge]][published-docs]
[![PyPI version][pypi-version-badge]][pypi-package]
[![Conda version][conda-version-badge]][conda-package]

Stoner Image measures the projected area of objects in digital microscope images.
It can open saved images or capture a frame from a camera available to Windows.
Set the image scale from a known feature length, the full image width or a
scale in pixels per length unit. The default unit is centimetres. Add dimensions
and scale bars to mark calibrated lengths on the image.

The application was developed to measure thin films grown on substrates. Its
selection tools help identify irregularly shaped films whose shade differs only
slightly from the surrounding substrate. For a film of uniform thickness, multiply
the measured area by the thickness to estimate the film volume. Dividing the
measured magnetic moment by that volume gives the film's average magnetisation.

The [user guide][published-docs] includes a real film and substrate image,
a synthetic image with a known area, and dark-mode screenshots of the
measurement workflow.

![Stoner Image with a film selection, offset dimension and labelled scale bar][app-screenshot]

## Install with Conda

Use a Conda-based Python distribution such as [Anaconda][anaconda] or
[Miniforge][miniforge]. Open a terminal with `conda` available and install the
released package from the `phygbu` channel.

```powershell
conda create -n stoner_image -c phygbu -c conda-forge python=3.13 stoner_image
```

Open **Stoner Image (stoner_image)** from the Windows Start menu, or run
`conda run -n stoner_image stoner-image` from a terminal.

To open an image directly, append its path to the launch command. On Windows, the
application selects the [Qt Windows Media Foundation backend][qt-multimedia]
when that plugin is present. Windows must expose the microscope as a camera. In
Windows **Settings → Privacy & security → Camera**, enable camera access for
desktop apps if access is disabled.

Use **Edit → Preferences** to follow the system theme or choose Light or Dark.
Choose a **Font size** in points or select **System default**. Restart Stoner
Image to apply font size changes.
Choose **Length unit** to use microns (µm), mm, cm, m or km for calibration and
area measurements. Changing the unit converts the current calibration immediately.

**Edit → Copy Image** (Ctrl+C) copies the displayed pixels at full image
resolution, including display adjustments. **Copy Image with Selection**
(Ctrl+Shift+C) also includes the coloured selection overlay. **Paste Image**
(Ctrl+V) opens a clipboard image as a fresh measurement source and resets the
display adjustments for that image.

### Windows Start menu and taskbar

Conda with `menuinst` 2 adds **Stoner Image (stoner_image)** to the Windows
Start menu when shortcuts are enabled. You can pin it to the taskbar. The
shortcut starts the app in its installed environment without a PowerShell script
or a change to execution policy.

For an editable checkout, run the shortcut installer from the repository in a
PowerShell session with `CONDA_EXE` set to your Conda executable.

```powershell
.\scripts\install_windows_start_menu.ps1
```

The checkout shortcut appears as **Stoner Image**. Run the installer again if
you move the checkout or environment.

## Measure a film

Start with an image that shows the film boundary and some surrounding substrate.
Calibrate the image, then use colour matching or trace an outline to select the
film. You can include several regions in the area measurement and exclude regions
that belong to the substrate.

1. Choose a folder in **Saved images** and select an image, or choose a camera,
   start the live feed, and click **Capture frame**. **File → Save image as PNG**
   saves the frozen image for later use. The Windows file dialogs can browse
   network drives available to your Windows session.
2. Choose **Calibrate → From Linear Feature**, click both ends of a feature of
   known length, and enter that length in the selected unit. The result fills
   **Scale** and updates the accepted area. You can also enter **Scale** directly
   in pixels per selected unit. A 0.5 cm feature spanning 250 image pixels gives
   500 px/cm. If the microscope reports the full field width, enter it under
   **Calibrate → Set Image Width**. Use a measurement at the current
   magnification and image size.
3. In the **Selection** icon row, choose **Point** and click a representative film
   pixel, or choose **Rectangle ROI** or **Ellipse ROI** and drag over a patch of
   film. The ROI histograms show the unselected pixels in the sample. The initial
   bands trim 5% from each tail of each channel, rounded down to whole pixels.
   The seed is the matching sample pixel nearest the ROI's geometric centre of
   mass. For a manual outline, choose **Polygon** and click its vertices.
   Return to the first vertex or press **C** to close the outline and preview the
   available pixels inside it. Press **Esc** to cancel an open outline.
4. The red, green, blue and greyscale histograms share a logarithmic count axis.
   Choose **R**, **G**, **B** or **K** to highlight that channel's band and show
   its seed marker. The other bands stay visible as faint guides. The cursor
   shows whether a drag moves the active band or resizes it. Click the active
   button again to dim all four bands and disable dragging. **Ctrl+↑** and
   **Ctrl+↓** expand and shrink the active band. **Ctrl+←** and **Ctrl+→** move
   it. These shortcuts edit all four bands when no channel is active.
   The readout just above the x-axis shows each band's inclusive bounds and
   number of matching intensity levels. **R 88–112 (25 levels)** includes both endpoints.
   The amber overlay previews pixels satisfying all four ranges and connected to
   the seed through shared pixel edges, including matches beyond the ROI.
   Polygon previews use the outline alone, independently of colour and
   connectivity.
5. Press **Enter** to accept the preview in teal and count it towards the area.
   Press **Shift+Enter** (or choose **Selection → Exclude**) to accept it in
   purple and omit its pixels from the area. Click or draw elsewhere to add
   another region. Included and excluded regions both reserve their pixels and
   block the growth of later matches.
6. Use **Point** to reopen an accepted region. For colour-based regions, you can
   edit the original seed's ranges. Press **Enter** to include the region or
   **Shift+Enter** to exclude it. Press **Esc** to cancel or **Delete** to remove it.

Press **Home** to fit the image to the viewport, or **F** to fill holes fully
enclosed by a trial selection. Before accepting a colour-matched trial, press
`+` to dilate it or `-` to erode it by one pixel along shared edges. Changing a
histogram range recalculates the preview from the seed and the new ranges.
Use **Flood fill** to add the unselected space connected to a clicked pixel.
Use **Brush** or **Eraser** to paint or remove pixels from the trial, and choose
a circle in **Brush size** to set the diameter.

### Improve separation between film and substrate

If the film and substrate have similar shades, make a trial selection that
includes both and click **Auto-colour correct**. The correction uses the original
pixels in the trial to stretch RGB and greyscale contrast across the whole image.
It keeps the trial selection and updates its histogram ranges.

Under **Display adjustments**, use **Tone** for brightness and contrast,
**Hue / Saturation** for colour and saturation, or **Colour balance** for
cyan–red, magenta–green, and yellow–blue adjustments. Use **Curves** to edit
the shared value or individual RGB transfer curves. Display adjustments recalculate
the active colour-matching preview using its current ranges. **Reset display**
clears the correction, sliders and curves. Accepted regions retain their
selected pixels.
During a live feed, focusing a display control pauses capture on the latest
frame. Moving focus outside **Display adjustments** resumes the camera with
the new settings.

### Read the measured area

**Accepted area**, between **Live camera** and **Saved images** on the left,
shows the included pixel count and the projected film area in the square of the
selected length unit. The area is the pixel count divided by the square of the scale.

The preview, selection, histograms, and saved PNGs use the same adjusted pixels.
When regions are committed, PNG alpha records inclusion and exclusion. PNG
metadata records the included pixel count and, when calibrated, the scale and
area. PNG export draws annotations at the source resolution and sets the alpha
of the annotation pixels to fully opaque.
Use **Copy Image with Selection** to include selection overlays in the clipboard image.
Images decoded by Qt at a higher bit depth are converted to 8-bit RGB. Editable
selections, annotations and calibration are stored for the current session.

### Annotate an image

Use the **Annotations** icons below **Selection** after calibrating the image.

- **Add Dimension** measures the distance between two clicks. Press **Enter**
  to place the dimension on the measured endpoints, or move the pointer and
  click a third time to position a parallel line with perpendicular extensions.
- **Add Scale Bar** takes a physical length, a thickness in image pixels and an
  optional length label. Move the preview into position and click to place it.
- **Remove Annotation** removes the annotation closest to the next image click.

In **Edit → Preferences**, the **Colours** tab sets the trial, accepted, excluded
and annotation colours. The **Annotations** tab sets the label font and size in
image pixels. See the [annotation guide](docs/annotations.rst) for the full workflow.

## Develop and package

For an editable development install, run these commands in a source checkout.

```powershell
conda env create -f environment.yml
conda run -n stoner_image python -m pip install -e . `
  --no-deps --no-build-isolation
```

Build the Sphinx user guide locally with the documentation dependencies.

```powershell
conda activate stoner_image
conda install -c conda-forge "sphinx>=8.0" "sphinx-better-theme>=0.1.5"
python -m sphinx -n -W -b html docs docs/_build/html
```

Open `docs/_build/html/index.html` after the build. The documentation workflow
checks pull requests and publishes documentation changes from `main` when the
repository's Pages source is set to **GitHub Actions**.

On Windows, install [HTML Help Workshop][html-help-workshop] and run
`conda run -n stoner_image python scripts/build_chm.py` to refresh the bundled
offline guide before packaging. The Packages workflow builds the CHM from the
same Sphinx sources and includes it in the wheel and Conda package.

```powershell
$env:QT_QPA_PLATFORM = 'offscreen'
$env:QT_QPA_FONTDIR = 'C:\Windows\Fonts'
conda run -n stoner_image ruff check
conda run -n stoner_image ruff format --check
conda run -n stoner_image python -m pytest --cov --cov-report=xml
conda run -n stoner_image python -m build --no-isolation
conda run -n stoner_image python -m twine check dist/*
conda run -n stoner_image conda-build conda-recipe `
  --override-channels -c conda-forge --no-anaconda-upload `
  --package-format 2 --output-folder conda-dist
```

The Conda recipe builds from the current checkout. GitHub Actions tests the
application on Windows and uploads the wheel, source distribution, and Conda
package as workflow artifacts. The [installation guide](docs/installation.rst)
covers the published Conda package and installation from a CI build.

To enable [Codacy coverage reporting][codacy], add the GitHub repository to Codacy
and store its project token as the GitHub Actions secret `CODACY_PROJECT_TOKEN`.
The test workflow uploads coverage for pushes to `main` when the secret is set.

## License

Copyright © 2026 University of Leeds. Stoner Image is released under the [MIT License][license].

[qt-multimedia]: https://doc.qt.io/qt-6/qtmultimedia-index.html
[codacy]: https://docs.codacy.com/coverage-reporter/
[tests-badge]: https://github.com/gb119/stoner_image/actions/workflows/tests.yml/badge.svg
[tests-workflow]: https://github.com/gb119/stoner_image/actions/workflows/tests.yml
[codacy-badge]: https://app.codacy.com/project/badge/Grade/df9cf65817b84bcdbbeeff26d33ec4e4
[codacy-dashboard]: https://app.codacy.com/gh/gb119/stoner_image/dashboard
[docs-badge]: https://github.com/gb119/stoner_image/actions/workflows/docs.yml/badge.svg?branch=main
[published-docs]: https://gb119.github.io/stoner_image/index.html
[app-screenshot]: docs/_examples/annotated-microscope.png
[anaconda]: https://www.anaconda.com/docs/getting-started/installation
[miniforge]: https://github.com/conda-forge/miniforge#miniforge
[pypi-version-badge]: https://img.shields.io/pypi/v/stoner-image
[pypi-package]: https://pypi.org/project/stoner-image/
[conda-version-badge]: https://img.shields.io/conda/v/phygbu/stoner_image?label=conda
[conda-package]: https://anaconda.org/phygbu/stoner_image
[license]: https://github.com/gb119/stoner_image/blob/main/LICENSE
[html-help-workshop]: https://community.chocolatey.org/packages/html-help-workshop/1.32.1
