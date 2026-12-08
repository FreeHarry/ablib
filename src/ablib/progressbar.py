# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Prints a progress bar to the command line or to a gui.
"""

import logging
import sys

from ablib.ospath import SIZE_UNITS

logger = logging.getLogger(__name__)


def std_printer(value):
    """Prints the value to the standard output"""
    sys.stdout.write(value)
    sys.stdout.flush()


# ============================================================================ #


class Value(float):
    """
    Standard value container for representing numbers of the progressbar. The
    properties convert bytes to the decimal units of ablib.ospath.SIZE_UNITS,
    e.g. use '{c.mb:.1f}' in a template.
    """

    @property
    def b(self):
        """Output byte value as B"""
        return self

    @property
    def kb(self):
        """Output byte value as KB"""
        return self / SIZE_UNITS["KB"]

    @property
    def mb(self):
        """Output byte value as MB"""
        return self / SIZE_UNITS["MB"]

    @property
    def gb(self):
        """Output byte value as GB"""
        return self / SIZE_UNITS["GB"]

    @property
    def tb(self):
        """Output byte value as TB"""
        return self / SIZE_UNITS["TB"]


class Bar:
    def __init__(
        self,
        maxval=0,
        curval=0,
        scope=100,
        width=30,
        bar="▒▒-",
        prefix="\r",
        suffix="",
        end="\n",
        template="|{bar:}| {p:>3.0f}% |",
        value_container=Value,
        printer=std_printer,
    ):
        """
        Prints a progress bar to a command line.
        maxval = the maximal value
        curval = the current value; that represented the actually state.
                 Normally zero at initializing.
        scope = the update scope of the progress bar that defines the number
                of increments/updates
        width = the width of the progress bar; if0 all other arguments
                after it (except 'printer') are ignored and only a numeric
                value is given to the printer
        bar = exactly three characters (right sign, pointer, left sign)
        prefix = the prefix string
        suffix = the suffix string
        end = the end string, if the progress is finish
        template = template, that representing the complete progress bar.
                   Possible fields are:
                    bar = the bar string
                    p = the current percentage value (float)
                    c = the current size value (float)
                    m = the maximal size value (float)
                   According to the given 'value_container', you can also
                   accessing the argument attributes of it (eg. 'c.mb').
        value_container = a container for representing the output numbers.
                          Must inherit from float or int.
        printer = the printer that prints the progressbar output; default
                  is sys.stdout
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

    def __reset_values(self, maxval=0, curval=0, **kwargs):
        """
        Reset the progress bar values.
        For the argument definition see the initializing of the class.
        """
        self.finalized = False
        self.cval = float(curval)  # current progress value
        self.mval = float(maxval)  # maximal progress value
        self.pval = self.__calc_pval(self.cval, self.mval)  # progress in %
        self.step = self.mval / self.scope  # progress step
        self.nlev = min(self.cval + self.step, self.mval)  # next progress level
        self.__dict__.update(kwargs)  # update/reset remaining attributes

    def __calc_pval(self, cval, mval):
        """
        Calculate the percent value (%) from given current value and given
        maximal value.
        """
        if mval:
            pval = 100.0 * (cval / mval)
            if pval > 100:
                pval = 100  # allow not higher than 100
        else:
            pval = 100
        return pval

    # ========== #

    def set(self, value, incremental=True, enforce=False):
        """
        Add the value to the progress actually state. Returns True if progress
        bar was updated defacto and False otherwise.
        value = the given value to update the progress bar
        incremental = if True, add the given value to the current state, else
                      set the value absolute.
        enforce = if True, it enforce the value setting/printing in any case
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

    def reset(self, *args, **kwargs):
        """
        Reset the progress bar values and set the printer to its initial state.
        For the argument definition see the initializing of the class.
        """
        self.__reset_values(*args, **kwargs)
        self.set(self.cval, enforce=True)  # initialize the printer, too

    def get(self):
        """Return the current value"""
        return self.cval

    def finalize(self, msg=None):
        """
        Finalize the progress bar, if it is necessary.
        msg = the finalize message, added to the progressbar. If None, the
              standard 'end' string from the class initialization is used.
              The message is only outputed, if the progressbar wasn't finalized
              already.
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
    def __init__(self, maxval=0, curval=0, scope=100, wxgauge=None):
        """
        Prints a progress to a gui progress bar. For the argument definition
        see the class Bar.

        Additional arguments:
        wxgauge = set and initialize a wx.Gauge bar at once.
        """
        super().__init__(
            maxval, curval, scope, 0, end=maxval, printer=lambda x: str(x)
        )

        self.guibar = None
        self.rangesetter = None
        if wxgauge:
            self.set_wxgauge(wxgauge)

    def reset(self, *args, **kwargs):
        """
        Reset the gui progress bar. Here the scope is used as range, because
        of the probable limited integer size of gui range.
        For the argument definition see the initializing of the class.
        """
        super().reset(*args, **kwargs)
        try:
            if self.rangesetter:
                self.rangesetter(self.scope)  # set scope as range
        except AttributeError:
            self.rangesetter = None

    def set_guibar(self, guibar, printer, rangesetter):
        """
        Set and initialize the gui bar.
        guibar = the gui bar window, e.g. wx.Gauge
        printer = the gui bar printer, e.g. wx.Gauge.SetValue
        rangesetter = the gui bar range setter, e.g. wx.Gauge.SetRange
        """
        self.guibar = guibar
        self.printer = printer
        self.rangesetter = rangesetter

    def set_wxgauge(self, guibar):
        """
        Set and initialize a wx.Gauge bar at once. The wx modul have to be
        loaded in one of the parent modules!
        guibar = the wx.Gauge window
        """
        wxyield = sys.modules["wx"].GetApp().Yield

        def gui_printer(x):
            guibar.SetValue(int(x))
            try:
                wxyield(onlyIfNeeded=False)
            except Exception as err:
                logger.debug(err)

        self.set_guibar(guibar, gui_printer, guibar.SetRange)
