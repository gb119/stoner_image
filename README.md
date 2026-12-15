# Stoner Image

Stoner Image measures the projected area of thin films in microscope images. It
can open saved images or capture a frame from a camera exposed to Windows.

## Install with Miniforge

In a Miniforge Prompt from the project directory, run:

```powershell
conda env create -f environment.yml
conda run -n stoner_image python -m pip install -e . --no-deps --no-build-isolation
conda run -n stoner_image python -m stoner_image
```

To open an image directly, append its path to the launch command. On Windows the
application selects the [Qt Windows Media Foundation backend][qt-multimedia]
when that plugin is present. Windows must expose the microscope as a camera. In
Windows **Settings → Privacy & security → Camera**, enable camera access for
desktop apps if access is disabled.

Use **Edit → Preferences** to follow the system theme or choose Light or Dark.
Stoner Image remembers the setting between launches.

**Edit → Copy Image** (Ctrl+C) copies the displayed pixels at full image
resolution, including display adjustments. **Copy Image with Selection**
(Ctrl+Shift+C) also includes the coloured selection overlay. **Paste Image**
(Ctrl+V) opens a clipboard image as a fresh measurement source and resets the
display adjustments for that image.

## Measure a film

1. Choose a folder in **Saved images** and select an image, or choose a camera,
   start the live feed, and click **Capture frame**. **File → Save image as PNG**
   saves the frozen image for later use.
2. Choose **Calibrate → From Linear Feature**, click both ends of a feature of
   known length, and enter that length in micrometres. The result fills **Scale**
   and updates the accepted area. You can also enter **Scale** directly in
   pixels per micrometre. A 50 µm feature spanning 250 image pixels gives
   5 px/µm. Use a feature measured at the current magnification and image size.
3. Under **Selection → Tool**, choose **Point** and click a representative film
   pixel, or choose **Rectangle ROI** or **Ellipse ROI** and drag over a patch of
   film. The ROI histograms show the unselected pixels in the sample. The initial
   bands trim 5% from each tail of each channel, rounded down to whole pixels.
   The seed is the matching sample pixel nearest the ROI's geometric centre of
   mass.
4. The white lines mark the seed's intensities in the red, green, blue, and
   greyscale histograms. Drag either edge of a shaded range to change its limits.
   The cursor shows whether the drag moves the whole band or resizes one edge.
   The amber overlay previews pixels satisfying all four ranges and connected to
   the seed through shared pixel edges, including matches beyond the ROI.
5. Press **Enter** to accept the preview. Accepted regions appear in teal. Click
   or draw elsewhere to add another region. Pixels in accepted regions are
   excluded from new matches, including from the paths used to connect pixels
   to the seed.
6. Use **Point** to click an accepted region and edit its original seed's ranges.
   Press **Enter** to commit the edit, **Esc** to cancel it, or **Delete** to remove
   the region.

Before accepting, press `+` to dilate or `-` to erode the preview by one pixel
along shared edges. To close small holes, apply as many dilations as needed,
then apply the same number of erosions to bring the outside edge back in. This
can also smooth narrow concavities. Changing a histogram range recomputes the
preview from the seed and the new ranges.

**Accepted area** sums all committed pixels and divides by the square of the
scale to report µm². Brightness and contrast affect the display. Selection and
histograms use the original 8-bit RGB data and its derived greyscale values.
Images decoded by Qt at a higher bit depth are converted to 8-bit RGB. PNG
exports contain the image pixels. Selection and calibration are session state.

## Develop and package

```powershell
$env:QT_QPA_PLATFORM = 'offscreen'
$env:QT_QPA_FONTDIR = 'C:\Windows\Fonts'
conda run -n stoner_image ruff check
conda run -n stoner_image ruff format --check
conda run -n stoner_image python -m pytest --cov --cov-report=xml
conda run -n stoner_image python -m build --no-isolation
conda run -n stoner_image python -m twine check dist/*
conda run -n stoner_image conda-build conda-recipe --override-channels -c conda-forge --no-anaconda-upload --package-format 2 --output-folder conda-dist
```

The Conda recipe builds from the current Git commit. GitHub Actions tests the
application on Windows and uploads the wheel, source distribution, and Conda
package as workflow artifacts. Install the generated Conda package with
`conda install -c conda-forge <path-to-package.conda>` or the wheel with
`python -m pip install <path-to-package.whl>`.

To enable [Codacy coverage reporting][codacy], add the GitHub repository to Codacy
and store its project token as the GitHub Actions secret `CODACY_PROJECT_TOKEN`.
The test workflow uploads coverage for pushes to `main` when the secret is set.

[qt-multimedia]: https://doc.qt.io/qt-6/qtmultimedia-index.html
[codacy]: https://docs.codacy.com/coverage-reporter/
