"""Schedule long-running tasks (LRT) in a thread."""

import contextlib
import logging
import queue
import threading
from collections.abc import Callable
from typing import Any

logger = logging.getLogger(__name__)


class TaskInterruptionError(Exception):
    """Raised to interrupt the current task of the scheduler."""

    pass


class LrtScheduler(threading.Thread):
    """Thread scheduling long-running tasks.

    Each new task is added to a queue. Either all queued tasks run one after
    the other, or only the last one within one loop interval.
    """

    def __init__(
        self, skip_preceding: bool = True, interval: float = 0.1
    ) -> None:
        """Start the scheduler.

        :param skip_preceding: Skip all preceding tasks queued within one loop
            interval and run only the last; otherwise run all in order.
        :param interval: Loop interval in seconds; ignored if ``skip_preceding``
            is `False`.
        """
        super().__init__()

        # Set controlling objects
        self.skip_preceding = skip_preceding
        self.interval = interval
        self.stop = threading.Event()
        # Tasks: [func, is_wx, args, kwargs]; None terminates the loop
        self.taskqueue: queue.Queue[list[Any] | None] = queue.Queue()
        self.is_terminated = False

        # Set the start parameters
        self.daemon = True
        self.start()

    def __call(
        self, func: Callable[..., object], *args: object, **kwargs: object
    ) -> None:
        """Run the task; an interruption or error only ends this task."""
        try:
            func(*args, **kwargs)
        except TaskInterruptionError:
            pass  # catch a task interruption and continue
        except Exception as err:
            logger.debug(err, exc_info=True)
        finally:
            self.stop.set()

    def run(self) -> None:
        """Run the scheduler loop."""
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
                    import wx  # noqa: PLC0415 - wx only for the wx tasks

                    wx.CallAfter(self.__call, func, *args, **kwargs)
                    self.stop.wait()  # implement waiting for wx.CallAfter
                    self.stop.clear()
                else:
                    # An interrupted task just ends; the loop continues
                    with contextlib.suppress(TaskInterruptionError):
                        func(*args, **kwargs)

            except Exception as err:
                logger.debug(err, exc_info=True)

        self.is_terminated = True

    def add(
        self, func: Callable[..., object], *args: object, **kwargs: object
    ) -> None:
        """Queue a task: ``func`` called with the remaining arguments."""
        task = [func, False, args, kwargs]
        self.taskqueue.put(task)

    def add_wx(
        self, func: Callable[..., object], *args: object, **kwargs: object
    ) -> None:
        """Queue a task like :meth:`add`, but run it in the GUI thread of wx."""
        task = [func, True, args, kwargs]
        self.taskqueue.put(task)

    def empty(self) -> bool:
        """Return `True` if no task is queued."""
        return self.taskqueue.empty()

    def interrupt(self, always: bool = False, wx_yield: bool = False) -> None:
        """Interrupt the running task if a new one is queued.

        Call it regularly inside a long-running task. It does nothing if the
        scheduler is terminated.

        :param always: Interrupt even without a new task.
        :param wx_yield: Process pending GUI events first.
        :raises TaskInterruptionError: To break the running task.
        """
        if not self.is_terminated:
            if wx_yield:
                try:
                    import wx  # noqa: PLC0415 - wx only for the wx tasks

                    wx.GetApp().Yield(onlyIfNeeded=False)
                except Exception as err:
                    logger.debug(err, exc_info=True)
            if always or not self.empty():
                raise TaskInterruptionError

    def terminate(self, timeout: float = 0) -> None:
        """Terminate the scheduler after the running task.

        Wait for it at most ``timeout`` seconds.
        """
        # Put an empty task (None) on the queue to trigger the termination of
        # the scheduler loop.
        self.taskqueue.put(None)
        self.join(timeout)
