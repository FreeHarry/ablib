"""Prints a progress bar to the command line or to a gui."""

import logging
import sys
from collections.abc import Callable
from typing import Any, Protocol, Self

from ablib.ospath import SIZE_UNITS

logger = logging.getLogger(__name__)

# Printer of the bar output: a string, or a number with width 0
type Printer = Callable[[Any], object]


class Gauge(Protocol):
    """A GUI progress bar like :class:`wx.Gauge`."""

    def SetValue(self, pos: int, /) -> object: ...  # noqa: N802 - mirrors wx.Gauge
    def SetRange(self, range: int, /) -> object: ...  # noqa: N802 - mirrors wx.Gauge


def std_printer(value: str) -> None:
    """Print the value to the standard output."""
    sys.stdout.write(value)
    sys.stdout.flush()


# ============================================================================ #


class Value(float):
    """Standard value container for the numbers of the progress bar.

    The properties convert bytes to the decimal units of
    ablib.ospath.SIZE_UNITS, e.g. use '{c.mb:.1f}' in a template.
    """

    @property
    def b(self) -> Self:
        """Output byte value as B."""
        return self

    @property
    def kb(self) -> float:
        """Output byte value as KB."""
        return self / SIZE_UNITS["KB"]

    @property
    def mb(self) -> float:
        """Output byte value as MB."""
        return self / SIZE_UNITS["MB"]

    @property
    def gb(self) -> float:
        """Output byte value as GB."""
        return self / SIZE_UNITS["GB"]

    @property
    def tb(self) -> float:
        """Output byte value as TB."""
        return self / SIZE_UNITS["TB"]


class Bar:
    def __init__(
        self,
        maxval: float = 0,
        curval: float = 0,
        scope: int = 100,
        width: int = 30,
        bar: str = "▒▒-",
        prefix: str = "\r",
        suffix: str = "",
        end: str | float = "\n",
        template: str = "|{bar:}| {p:>3.0f}% |",
        value_container: type[float] = Value,
        printer: Printer = std_printer,
    ) -> None:
        """Print a progress bar to a command line.

        :param maxval: Maximal value.
        :param curval: Current value, the actual state; normally zero at
            initialisation.
        :param scope: Update scope; the number of increments/updates.
        :param width: Width of the bar; if 0, all following arguments except
            'printer' are ignored and the printer gets a numeric value.
        :param bar: Exactly three characters (right sign, pointer, left sign).
        :param prefix: Prefix string.
        :param suffix: Suffix string.
        :param end: End string when the progress is finished.
        :param template: Template of the complete progress bar. Fields: bar
            (the bar string), p (current percentage, float), c (current size,
            float), m (maximal size, float). The attributes of the
            'value_container' are accessible too (e.g. 'c.mb').
        :param value_container: Container for the output numbers; must
            inherit from float or int.
        :param printer: Printer of the progress bar output; default is
            sys.stdout.
        """
        self.scope = scope
        self.width = width
        self.bar = bar
        self.prefix = prefix
        self.suffix = suffix
        self.end = end
        self.template = template
        self.value_container = value_container
        self.printer = printer

        self.__reset_values(maxval, curval)

    # ========== #

    def __reset_values(
        self, maxval: float = 0, curval: float = 0, **kwargs: object
    ) -> None:
        """Reset the progress bar values; arguments as in the class."""
        self.finalized = False
        self.cval = float(curval)  # current progress value
        self.mval = float(maxval)  # maximal progress value
        self.pval = self.__calc_pval(self.cval, self.mval)  # progress in %
        self.step = self.mval / self.scope  # progress step
        self.nlev = min(self.cval + self.step, self.mval)  # next progress level
        self.__dict__.update(kwargs)  # update/reset remaining attributes

    def __calc_pval(self, cval: float, mval: float) -> float:
        """Return the percentage of the current to the maximal value."""
        if mval:
            pval = 100.0 * (cval / mval)
            if pval > 100:
                pval = 100  # allow not higher than 100
        else:
            pval = 100
        return pval

    # ========== #

    def set(
        self, value: float, incremental: bool = True, enforce: bool = False
    ) -> bool | None:
        """Add the value to the current progress state.

        Return `True` if the progress bar was actually updated, else `False`.

        :param value: Value to update the progress bar with.
        :param incremental: Add the value to the current state, else set it
            absolute.
        :param enforce: Set and print the value in any case.
        """
        if incremental:
            self.cval += float(value)
        else:
            self.cval = float(value)

        # Return and don't update if current value < next value
        if not enforce and ((self.cval < self.nlev) or self.finalized):
            return

        self.pval = self.__calc_pval(self.cval, self.mval)

        # Reset next level
        self.nlev = self.cval + self.step
        if self.nlev > self.mval:
            self.nlev = self.mval

        # Avoid overloaded progress value
        if self.cval > self.mval:
            self.cval = self.mval

        # Calculate bar output values
        if self.width:
            # Output to a string printer
            # build the bar
            if self.pval:
                width = self.width - 1  # reduce, because of pointer char!
                if self.mval:
                    right = int(width * self.pval * 0.01)
                    left = width - right
                else:
                    right, left = width, 0
                if not left:
                    bar = self.bar[0] * self.width
                else:
                    bar = self.bar[0] * right + self.bar[1] + self.bar[2] * left
            else:
                bar = self.bar[2] * self.width

            # Write the bar to the current string printer; use
            # 'value_container' only for outputting
            self.printer(
                self.prefix
                + self.template.format(
                    bar=bar,
                    p=self.value_container(self.pval),
                    c=self.value_container(self.cval),
                    m=self.value_container(self.mval),
                )
                + self.suffix
            )
        else:
            # Output to a gui printer; set the value in relation to the scope
            # and not to the real maximal value. The scope is the range!
            self.printer(self.scope * self.pval * 0.01)

        # Finish (finalize) the bar
        if self.cval == self.mval:
            if self.end:
                self.printer(self.end)
            self.finalized = True
        return True

    def reset(self, *args: float, **kwargs: object) -> None:
        """Reset the progress bar values and the printer to its initial state.

        For the argument definition see the initializing of the class.
        """
        self.__reset_values(*args, **kwargs)
        self.set(self.cval, enforce=True)  # initialize the printer, too

    def get(self) -> float:
        """Return the current value."""
        return self.cval

    def finalize(self, msg: str | float | None = None) -> None:
        """Finalise the progress bar if necessary.

        :param msg: Final message added to the progress bar; `None` uses the
            'end' string of the class. It is only output if the bar wasn't
            finalised already.
        """
        self.nlev = self.cval  # equalize, because next step can't be triggered!
        self.set(0)  # first, try to finalize in the 'normal' way
        if not self.finalized:
            if msg is None:
                msg = self.end
            if msg:
                self.printer(msg)
            self.finalized = True


class GuiBar(Bar):
    def __init__(
        self,
        maxval: float = 0,
        curval: float = 0,
        scope: int = 100,
        wxgauge: Gauge | None = None,
    ) -> None:
        """Print the progress to a GUI progress bar.

        ``wxgauge`` is set and initialised at once. For the other arguments see
        :class:`Bar`.
        """
        super().__init__(
            maxval, curval, scope, 0, end=maxval, printer=lambda x: str(x)
        )

        self.guibar: object = None
        self.rangesetter: Callable[[int], object] | None = None
        if wxgauge:
            self.set_wxgauge(wxgauge)

    def reset(self, *args: float, **kwargs: object) -> None:
        """Reset the GUI progress bar; arguments as in the class.

        The scope is used as range, because a GUI range may have a limited
        integer size.
        """
        super().reset(*args, **kwargs)
        try:
            if self.rangesetter:
                self.rangesetter(self.scope)  # set scope as range
        except AttributeError:
            self.rangesetter = None

    def set_guibar(
        self,
        guibar: object,
        printer: Printer,
        rangesetter: Callable[[int], object] | None,
    ) -> None:
        """Set and initialise the GUI bar.

        :param guibar: GUI bar window, e.g. wx.Gauge.
        :param printer: GUI bar printer, e.g. wx.Gauge.SetValue.
        :param rangesetter: GUI bar range setter, e.g. wx.Gauge.SetRange.
        """
        self.guibar = guibar
        self.printer = printer
        self.rangesetter = rangesetter

    def set_wxgauge(self, guibar: Gauge) -> None:
        """Set and initialise the gauge ``guibar`` at once.

        The wx module has to be loaded in one of the parent modules!
        """
        wxyield = sys.modules["wx"].GetApp().Yield

        def gui_printer(x: float) -> None:
            guibar.SetValue(int(x))
            try:
                wxyield(onlyIfNeeded=False)
            except Exception as err:  # noqa: BLE001 - yield is optional
                logger.debug(err)

        self.set_guibar(guibar, gui_printer, guibar.SetRange)
