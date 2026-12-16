"""Define the supported length units and their conversion to centimetres."""

from dataclasses import dataclass


@dataclass(frozen=True)
class LengthUnit:
    """Describe a length unit for calibration and area measurement.

    Attributes:
        symbol (str):
            Abbreviation used in the interface and exported metadata.
        name (str):
            Singular name of the unit.
        centimetre_exponent (int):
            Power of ten giving the number of centimetres in one unit.
    """

    symbol: str
    name: str
    centimetre_exponent: int

    @property
    def centimetres(self) -> float:
        """Return the length of one unit in centimetres.

        Returns:
            (float):
                Conversion factor from this unit to centimetres.
        """
        return 10.0**self.centimetre_exponent


LENGTH_UNITS = {
    unit.symbol: unit
    for unit in (
        LengthUnit("µm", "micron", -4),
        LengthUnit("mm", "millimetre", -1),
        LengthUnit("cm", "centimetre", 0),
        LengthUnit("m", "metre", 2),
        LengthUnit("km", "kilometre", 5),
    )
}
DEFAULT_LENGTH_UNIT = LENGTH_UNITS["cm"]
