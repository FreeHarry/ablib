"""Show a progress bar on the command line or in a GUI."""

import logging
import sys
from collections.abc import Callable
from typing import Any, Protocol, Self, cast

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
    """Standard container for the numbers of the progress bar.

    The properties convert bytes to the units of
    :data:`ablib.ospath.SIZE_UNITS`; use e.g. ``{c.mb:.1f}`` in a template.
    """

    @property
    def b(self) -> Self:
        """The bytes unchanged."""
        return self

    @property
    def kb(self) -> float:
        """The bytes in KB."""
        return self / SIZE_UNITS["KB"]

    @property
    def mb(self) -> float:
        """The bytes in MB."""
        return self / SIZE_UNITS["MB"]

    @property
    def gb(self) -> float:
        """The bytes in GB."""
        return self / SIZE_UNITS["GB"]

    @property
    def tb(self) -> float:
        """The bytes in TB."""
        return self / SIZE_UNITS["TB"]


class Bar:
    """Progress bar for the command line."""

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
        """Set the range and the look of the progress bar.

        :param maxval: Maximal value.
        :param curval: Current value; normally zero at the start.
        :param scope: Number of updates until the maximal value is reached.
        :param width: Width of the bar in characters. If 0, ``printer`` gets a
            number from 0 to ``scope`` instead of a string and finally ``end``;
            the other arguments below are ignored.
        :param bar: Exactly three characters: filled part, pointer, remaining
            part.
        :param prefix: Text before the progress bar.
        :param suffix: Text after the progress bar.
        :param end: Text printed when the progress is finished.
        :param template: Format string of the progress bar. Fields: ``bar`` (the
            bar string), :code:`p` (current percentage), :code:`c` (current
            value), :code:`m` (maximal value). The numbers have the attributes
            of ``value_container``, e.g. :code:`c.mb`.
        :param value_container: Type of the output numbers; must inherit from
            :class:`float` or :class:`int`.
        :param printer: Function that outputs the progress bar; default is
            :data:`sys.stdout`.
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
        """Reset the progress values; the arguments are those of the class."""
        self.__dict__.update(kwargs)  # first, as the step depends on the scope
        self.finalized = False
        self.cval = float(curval)  # current progress value
        self.mval = float(maxval)  # maximal progress value
        self.pval = self.__calc_pval(self.cval, self.mval)  # progress in %
        self.step = self.mval / self.scope  # progress step
        self.nlev = min(self.cval + self.step, self.mval)  # next progress level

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
        """Update the progress; return `True` if the bar was printed.

        :param value: Value to add to the current one.
        :param incremental: If `False`, ``value`` replaces the current value.
        :param enforce: Print the bar in any case, not only if the next update
            of the scope is reached.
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
        """Reset the progress values and print the bar.

        The arguments are those of the class.
        """
        self.__reset_values(*args, **kwargs)
        # Initialise the printer, too
        self.set(self.cval, incremental=False, enforce=True)

    def get(self) -> float:
        """Return the current value."""
        return self.cval

    def finalize(self, msg: str | float | None = None) -> None:
        """Finish the progress bar, if it isn't finished already.

        ``msg`` is printed if the maximal value isn't reached; `None` uses the
        :code:`end` text of the class.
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
    """Progress bar shown in a GUI gauge."""

    def __init__(
        self,
        maxval: float = 0,
        curval: float = 0,
        scope: int = 100,
        wxgauge: Gauge | None = None,
    ) -> None:
        """Set the gauge, or do it later with :meth:`set_wxgauge`.

        For the other arguments see :class:`Bar`.
        """
        super().__init__(
            maxval, curval, scope, 0, end=scope, printer=lambda x: str(x)
        )

        self.guibar: object = None
        self.rangesetter: Callable[[int], object] | None = None
        if wxgauge:
            self.set_wxgauge(wxgauge)

    def reset(self, *args: float, **kwargs: object) -> None:
        """Reset the GUI progress bar; the arguments are those of the class.

        The range of the GUI bar is set to :code:`scope`, because a GUI range
        may have a limited integer size.
        """
        # The end is the full range, also if the scope changes
        scope = cast("int", kwargs.get("scope", self.scope))
        kwargs.setdefault("end", scope)
        # Before the value, which must be in the range
        try:
            if self.rangesetter:
                self.rangesetter(scope)
        except AttributeError:
            self.rangesetter = None
        super().reset(*args, **kwargs)

    def set_guibar(
        self,
        guibar: object,
        printer: Printer,
        rangesetter: Callable[[int], object] | None,
    ) -> None:
        """Set the GUI bar; its range is set by the next :meth:`reset`.

        :param guibar: GUI bar window, e.g. a :class:`wx.Gauge`.
        :param printer: Function that sets its value, e.g.
            :meth:`wx.Gauge.SetValue`.
        :param rangesetter: Function that sets its range, e.g.
            :meth:`wx.Gauge.SetRange`.
        """
        self.guibar = guibar
        self.printer = printer
        self.rangesetter = rangesetter

    def set_wxgauge(self, guibar: Gauge) -> None:
        """Set a :class:`wx.Gauge` as GUI bar; needs a :class:`wx.App`."""
        wxyield = sys.modules["wx"].GetApp().Yield

        def gui_printer(x: float) -> None:
            guibar.SetValue(int(x))
            try:
                wxyield(onlyIfNeeded=False)
            except Exception as err:
                logger.debug(err, exc_info=True)  # yield is optional

        self.set_guibar(guibar, gui_printer, guibar.SetRange)
