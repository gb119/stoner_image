Install and open Stoner Image
=============================

Install on Windows
------------------

Install `Miniforge <https://github.com/conda-forge/miniforge#miniforge>`_ and
open a Miniforge Prompt. For a published release, install the wheel in your
activated environment with ``python -m pip install stoner-image``, or install
the Conda package with
``conda install -n stoner_image -c phygbu -c conda-forge stoner_image``.

To install from a CI build, open a successful build in
the `Packages workflow`_, download and extract the **python-packages**
artifact, then switch to the directory containing the wheel. Replace the
filename in the example if your download has a different version.

.. code-block:: powershell

   conda create -n stoner_image python=3.13
   conda activate stoner_image
   python -m pip install .\stoner_image-0.1.0-py3-none-any.whl
   python -m stoner_image

If you already have a ``stoner_image`` environment, use it for the install and
launch commands. The Packages workflow also provides a **conda-package**
artifact for installations managed by Conda. Prepare the environment from the
repository's ``environment.yml`` first. Then extract the ``.conda`` file and
run ``conda install -n stoner_image`` followed by its local path. The
dependencies must already be present when installing a local Conda file.

If you have downloaded or cloned the repository, you can install from that
directory instead. This uses the Conda environment supplied with the project.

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

If you have a repository checkout, open PowerShell from that directory in a
Miniforge session with ``CONDA_EXE`` set. Run the installer for your Windows
account.

.. code-block:: powershell

   .\scripts\install_windows_start_menu.ps1

Open **Stoner Image** from the Start menu. You can pin the shortcut to the
taskbar. Run the installer again if you move the checkout or the Conda
environment.

Choose a theme and font size
----------------------------

Open :menuselection:`Edit --> Preferences` to choose the system theme, Light
or Dark. Choose the system font size or a size in points. Restart Stoner
Image to apply a new font size.

Open the user guide and check the version
-----------------------------------------

Choose :menuselection:`Help --> User Guide` to open this guide. On Windows,
the application opens the bundled copy for offline use when it is available.
Otherwise, it opens the online guide in your browser. Choose
:menuselection:`Help --> About Stoner Image` to see the installed version.

.. _Packages workflow: https://github.com/gb119/stoner_image/actions/workflows/packages.yml
