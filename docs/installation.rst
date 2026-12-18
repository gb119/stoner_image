Install and open Stoner Image
=============================

Install on Windows
------------------

Use a Conda-based Python distribution such as `Anaconda`_ or `Miniforge`_.
Open a terminal with ``conda`` available and create an environment with the
`Stoner Image Conda package`_ from ``phygbu``. Conda obtains its dependencies
from ``conda-forge``.

.. code-block:: powershell

   conda create -n stoner_image -c phygbu -c conda-forge python=3.13 stoner_image

Open **Stoner Image (stoner_image)** from the Start menu, or run
``conda run -n stoner_image stoner-image`` from a terminal.

If the environment already exists, install the package into it with
``conda install -n stoner_image -c phygbu -c conda-forge stoner_image``.
To upgrade an installed copy later, use the same command with ``conda update``.

Install from a CI build
-----------------------

To try an unreleased build, download the **conda-package** artifact from a
successful run of the `Packages workflow`_. Prepare the environment using the
repository's ``environment.yml`` first. Extract the ``.conda`` file and run
``conda install -n stoner_image`` followed by the local path to that file.
The dependencies must already be present when installing a local Conda file.

Develop from a source checkout
------------------------------

For an editable development install, run these commands in the checkout.

.. code-block:: powershell

   conda env create -f environment.yml
   conda activate stoner_image
   python -m pip install -e . --no-deps --no-build-isolation
   python -m stoner_image

Open a saved image or camera frame
----------------------------------

* **Saved image:** choose a folder in **Saved images** and select an image, or
  use :menuselection:`File --> Open image`. To open a file at startup, append
  its quoted path to the launch command.
* **Microscope camera:** choose the device under **Live camera**, click
  **Start live feed**, then click **Capture frame** to freeze the image for
  calibration and selection. Windows must recognise the microscope as a video
  input. See :doc:`troubleshooting` if the camera is missing or the preview
  stays blank.
* **Clipboard:** use :menuselection:`Edit --> Paste Image` to start a new
  measurement from an image on the clipboard.

Start menu and taskbar
----------------------

Conda with ``menuinst`` 2 adds **Stoner Image (stoner_image)** to the Windows
Start menu when shortcuts are enabled. The name reflects the installation
environment. You can pin the shortcut to the taskbar. It launches the app
through Conda without a PowerShell script or a change to execution policy.

For an editable installation from a repository checkout, open PowerShell
in the checkout with ``CONDA_EXE`` set to your Conda executable. Run the
installer for your Windows account.

.. code-block:: powershell

   .\scripts\install_windows_start_menu.ps1

The checkout shortcut appears as **Stoner Image**. Run the installer again
if you move the checkout or the Conda environment.

Choose a theme and font size
----------------------------

On the **General** tab in :menuselection:`Edit --> Preferences`, choose the
system theme, Light or Dark. Choose the system font size or a size in points.
Restart Stoner Image to apply a new font size. See :doc:`annotations` for the
selection colours and annotation label settings.

Open the user guide and check the version
-----------------------------------------

Choose :menuselection:`Help --> User Guide` to open this guide. On Windows,
the application opens the bundled copy for offline use when it is available.
Otherwise, it opens the online guide in your browser. Choose
:menuselection:`Help --> About Stoner Image` to see the installed version
and copyright. Open **MIT License** in that dialog to read the licence.

.. _Packages workflow: https://github.com/gb119/stoner_image/actions/workflows/packages.yml
.. _Stoner Image Conda package: https://anaconda.org/phygbu/stoner_image
.. _Anaconda: https://www.anaconda.com/docs/getting-started/installation
.. _Miniforge: https://github.com/conda-forge/miniforge#miniforge
