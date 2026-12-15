# Repository instructions

* Run development commands in the Miniforge `stoner_image` environment.
  Prefer `conda run -n stoner_image` for non-interactive shells. Use
  `conda run --prefix .conda` if the environment was created in the checkout.
  On Windows, use the Miniforge installation if another Conda is on PATH.
* Use Ruff for linting and formatting. Keep image processing independent of
  Qt and keep hardware access behind the camera interface.
* Place focused tests under `tests/unit` and application workflows under
  `tests/integration`. Use deterministic synthetic images and camera doubles
  so CI does not require a webcam or microscope.
* Run Qt tests offscreen and use `QT_QPA_FONTDIR=C:\Windows\Fonts` on
  Windows. Manage widgets with pytest-qt and stop cameras and timers when the
  window closes.
* Keep the runtime dependencies in the Conda recipe in sync with the wheel
  dependencies. Conda supplies the Qt Multimedia binding separately.
