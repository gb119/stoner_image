# Repository instructions

- Run development commands in the Miniforge `stoner_image` environment.
  Prefer `conda run -n stoner_image` for non-interactive shells. Use
  `conda run --prefix .conda` if the environment was created in the checkout.
  On Windows, use the Miniforge installation if another Conda is on PATH.
- Use Ruff for linting and formatting. Keep image processing independent of
  Qt and keep hardware access behind the camera interface.
- Place focused tests under `tests/unit` and application workflows under
  `tests/integration`. Use deterministic synthetic images and camera doubles
  so CI does not require a webcam or microscope.
- Run Qt tests offscreen and use `QT_QPA_FONTDIR=C:\Windows\Fonts` on
  Windows. Manage widgets with pytest-qt and stop cameras and timers when the
  window closes.
- Keep the runtime dependencies in the Conda recipe in sync with the wheel
  dependencies. Conda supplies the Qt Multimedia binding separately.

## Docstring formatting

Apply these rules to all Python docstrings for functions, classes, methods, and
modules:

- Use Google-style docstrings.
- Use British English.
- Start with a one-line summary on the opening line and end it with a period.

For end-user documentation docstrings on concrete classes in the plugins hierarchy, do the
following:

- Start with a description of the purpose of the plugin aimed at the end user doing
  measurements.
- Describe the configuration tabs and options for the end-user audience.
- Describe the instance attributes (including inherited ones) for the more advanced user
  interacting via the Script tab or QtConsole.
- Give examples of interacting with the plugin via the console.

For public classes, methods, and functions, do the following:

- Use ``Args:`` for positional arguments.
- Use ``Keyword Parameters:`` for keyword arguments.
- Format parameters as ``name (type):`` followed by an indented description.
- Use ``Returns:`` for return values.
  - For a single return value, use ``(type):`` followed by an indented
    description.
  - For tuples, document each returned value as a separate value block.
- Use ``Raises:`` for explicitly raised exceptions.
- Use ``Attributes:`` for class attributes, using the same structure as
  parameters.
- Use ``Notes:`` for algorithm details or similar supporting information.
- Use ``Examples:`` for usage examples.
- Document constructor behaviour in the class docstring rather than in the
  ``__init__`` docstring.

For private methods and functions:

- If used outside the immediate scope (e.g. by subclasses or other modules),
  document them like public APIs.
- Otherwise, only the summary is required; other sections are optional.

For module docstrings:

- Include a brief overview of the module contents and their common themes.

## Code formatting

### Naming

The following apply to entities created by Copilot. Unless specifically
instructed, do not rename existing entities that do not conform to the
following.

- Classes: PascalCase
- Functions, methods, and non-module-level variables: snake_case
- Module-level variables: CAPITAL_CASE

### Imports

Group imports in this order:

- standard library imports
- well-known third-party packages such as numpy, matplotlib, scipy, pandas
- other third party packages
- imports from within this package, including relative imports

Within each group, do the following:

- sort imports alphabetically.
- combine imports from the same module where practical

### Line length

- Use a maximum line length of 79 characters in user examples.
- Use a maximum line length of 119 characters elsewhere.
- Otherwise, follow Black formatting conventions.
- Avoid line splits incompatible with the Python versions specified in the
  package build scripts.
- Remove trailing whitespace at the end of lines.
- Ensure blank lines only contain an end of line character and not any other
  whitespace.

## Test guidance

- Keep unit tests focused on one production module, widget or contract. Keep
  workflows involving several components under `tests/integration` and use
  descriptive `test_<thing>.py` filenames.
- Test observable behaviour and contracts. Avoid duplicate assertions of
  defaults and add coverage where it improves confidence. Use deterministic
  synthetic inputs, camera doubles and temporary settings. Avoid arbitrary
  sleeps unless timing itself is under test.
- Register top-level Qt widgets with `managed_qt_widget`. Keep strong references
  until teardown, close widgets before deletion, drain deferred-delete events
  and collect cycles on the GUI thread. Close lifecycle-sensitive child widgets
  explicitly in their owner's `closeEvent`.
- Use this entry point to run test modules directly from an IDE.

  ```python
  if __name__ == "__main__":
      raise SystemExit(pytest.main([__file__, "--pdb"]))
  ```

- When splitting a large test module, move one behaviour-focused group at a
  time. Preserve existing assertions, run the source and destination modules,
  and compare full collection before and after the move. Record what moved,
  what remains and the verification commands in `notes/testing_restructure_plan.md`.

## Issues and bugs discovered during Copilot and other LLM operations

If a new issue or bug is discovered during editing or creating other features,
create a GitHub issue to track it. When creating issues, include:

- A clear, descriptive title
- The file path and line number where the issue occurs
- A detailed description of the issue
- Steps to reproduce (if applicable)
- Suggested fixes or approaches (if known)
- Appropriate labels (bug, enhancement, documentation, etc.)

If a GitHub issue is fixed during your work, close the issue with a reference to
the commit or PR that fixed it.

## Markdown formatting

When changing Markdown files, follow these guidelines:

- Use markdownlint to identify errors in Markdown formatting and fix any it
  flags.
- Use a maximum line length of 119 characters.
- Use British English spellings in text except where code requires differently.
- Pay particular attention to spacing around lists, headers and code blocks.
- Verify that files referenced in Markdown files, such as images, actually exist.
