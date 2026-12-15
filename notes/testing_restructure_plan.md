# Test migration plan

## Application preferences

The theme and font size workflows moved from `tests/integration/test_app.py` to
`tests/integration/test_preferences.py`. The camera double, temporary settings
and managed window fixture live in `tests/integration/conftest.py`. The original
test names and assertions were retained. Acquisition, calibration, selection,
clipboard and display adjustment workflows remain in `test_app.py`.

All 21 integration cases passed after the move. Collection before and after
contained the same 37 cases, with only the two preferences cases changing modules.
Use the following commands to repeat the checks.

```powershell
$env:QT_QPA_PLATFORM = 'offscreen'
$env:QT_QPA_FONTDIR = 'C:\Windows\Fonts'
conda run -n stoner_image python -m pytest tests/integration
conda run -n stoner_image python -m pytest --collect-only -q
conda run -n stoner_image python -m pytest
```
