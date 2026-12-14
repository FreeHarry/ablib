"""Helps to schedule and update long running tasks (LRT), based on threading."""

import contextlib
import logging
import queue
import threading

import wx

logger = logging.getLogger(__name__)


class TaskInterruption(Exception):
    """Use it to interrupts the current schedule task"""

    pass


class LrtScheduler(threading.Thread):
    """Thread scheduling long-running tasks.

    Each new task is added to a queue. Either all queued tasks run one after
    the other, or only the last one within one loop interval.
    """

    def __init__(self, skip_preceding=True, interval=0.1):
        """Initialise the scheduler.

        :param skip_preceding: Skip all preceding tasks queued within one loop
            interval and run only the last; otherwise run all in order.
        :param interval: Schedule interval in seconds or fractions of it;
            ignored if 'skip_preceding' is False.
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
                    # An interrupted task just ends; the loop continues
                    with contextlib.suppress(TaskInterruption):
                        func(*args, **kwargs)

            except Exception as err:
                logger.debug(err)

        self.is_terminated = True

    def add(self, func, *args, **kwargs):
        """Add a new task to the scheduler queue.

        :param func: Task function.
        :param args: Task function arguments.
        :param kwargs: Task function keyword arguments.
        """
        task = [func, False, args, kwargs]
        self.taskqueue.put(task)

    def add_wx(self, func, *args, **kwargs):
        """Add a new wxPython task to the scheduler queue.

        It uses wx.CallAfter() internally. The wx module has to be loaded in
        one of the parent modules!

        :param func: Task function.
        :param args: Task function arguments.
        :param kwargs: Task function keyword arguments.
        """
        task = [func, True, args, kwargs]
        self.taskqueue.put(task)

    def empty(self):
        """Returns True if the task queue is currently empty"""
        return self.taskqueue.empty()

    def interrupt(self, always=False, wx_yield=False):
        """Interrupt the current task within the scheduler loop.

        It interrupts if there is a new task in the queue or argument
        ``always`` is `True`. If the scheduler loop is already finished,
        nothing is done. Calling this function inside a long running task will
        break its execution.

        :param always: Always trigger an interruption.
        :param wx_yield: Call the equivalent wxPython function.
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
        """Terminate the task scheduler.

        :param timeout: Same meaning as in threading.Thread().join().
        """
        # Put an empty task (None) on the queue to trigger the termination of
        # the scheduler loop.
        self.taskqueue.put(None)
        self.join(timeout)
