# ============================================================================ #
# Author and Copyright © 2004-2024 Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Helps to schedule and update long running tasks (LRT), based on threading.
"""

import logging
import queue
import threading

import wx

logger = logging.getLogger(__name__)


class TaskInterruption(Exception):
    """Use it to interrupts the current schedule task"""

    pass


class LrtScheduler(threading.Thread):
    """
    This thread controls the scheduling of long running tasks. Each new task
    is added to a queue. You can control if you want to execute all queueing
    tasks one after the other or only the last of it within one loop interval.
    """

    def __init__(self, skip_preceding=True, interval=0.1):
        """
        Initialize the scheduler.
        skip_preceding = if True all preceding tasks in the queue and within one
                         loop interval will be skipped. Only the last task is
                         executed. Otherwise all are executed one after the
                         other.
        interval = the schedule interval in seconds or fractions of it. If
                   'skip_preceding' is False, it is ignored.
        """
        super().__init__()

        # Set controlling objects
        self.skip_preceding = skip_preceding
        self.interval = interval
        self.stop = threading.Event()
        self.taskqueue = queue.Queue()
        self.is_terminated = False

        # Set the start parameters
        self.daemon = True
        self.start()

    def __call(self, func, *args, **kwargs):
        try:
            func(*args, **kwargs)
        except TaskInterruption:
            pass  # catch a task interruption and continue
        except Exception as err:
            logger.debug(err)
        finally:
            self.stop.set()

    def run(self):
        """Presents the scheduler loop"""
        while not self.skip_preceding or not self.stop.wait(self.interval):
            try:
                # Process the queueing tasks
                if self.skip_preceding:
                    # Remove all tasks from the queue, except the last one. It
                    # is kept and will be executed later in this loop interval.
                    break_subloop = False
                    while self.taskqueue.qsize() > 1:
                        task = self.taskqueue.get_nowait()
                        self.taskqueue.task_done()
                        if task is None:
                            break_subloop = True
                            break
                    if break_subloop:
                        break

                task = self.taskqueue.get()
                self.taskqueue.task_done()
                if task is None:
                    break

                # Call the function and wait for finishing
                func, is_wx, args, kwargs = task
                if is_wx:
                    wx.CallAfter(self.__call, func, *args, **kwargs)
                    self.stop.wait()  # implement waiting for wx.CallAfter
                    self.stop.clear()
                else:
                    try:
                        func(*args, **kwargs)
                    except TaskInterruption:
                        pass  # catch a task interruption and continue

            except Exception as err:
                logger.debug(err)

        self.is_terminated = True

    def add(self, func, *args, **kwargs):
        """
        Add a new task to the scheduler queue.
        func = the task function
        args = task function arguments
        kwargs = task function key arguments
        """
        task = [func, False, args, kwargs]
        self.taskqueue.put(task)

    def add_wx(self, func, *args, **kwargs):
        """
        Add a new wxPython task to the scheduler queue. It uses wx.CallAfter()
        internally. The wx module have to be loaded in one of the parent
        modules!
        func = the task function
        args = task function arguments
        kwargs = task function key arguments
        """
        task = [func, True, args, kwargs]
        self.taskqueue.put(task)

    def empty(self):
        """Returns True if the task queue is currently empty"""
        return self.taskqueue.empty()

    def interrupt(self, always=False, wx_yield=False):
        """
        Interrupts the current task within the scheduler loop if there is a new
        task in the queue or argument ``always`` is `True`.  If the scheduler
        loop is already finished, nothing is done. Calling this function inside
        a long running task will break its execution.
        always = if True, enforce to trigger an interruption
        wx_yield = if True, call the equivalent wxPython function
        """
        if not self.is_terminated:
            if wx_yield:
                try:
                    wx.GetApp().Yield(onlyIfNeeded=False)
                except Exception as err:
                    logger.debug(err)
            if always or not self.empty():
                raise TaskInterruption

    def terminate(self, timeout=0):
        """
        Terminate the task scheduler.
        timeout = same meaning as in threading.Thread().join()
        """
        # Put an empty task (None) on the queue to trigger the termination of
        # the scheduler loop.
        self.taskqueue.put(None)
        self.join(timeout)
