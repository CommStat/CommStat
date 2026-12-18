"""Run validation steps through the real Qt dispatcher, without manual pumping."""
import faulthandler
import inspect
import traceback


class QtDelay:
    """Yield until a Qt timer fires; permits native window/focus events to run."""
    def __init__(self, milliseconds=20):
        self.milliseconds = milliseconds

    def __await__(self):
        yield self.milliseconds


def run_qt_validation(callback, on_failure=None, timeout_seconds=180):
    """Run a sync/coroutine callback and return a reliable CLI exit status.

    Coroutine steps may await QtDelay. Each step returns to QApplication's
    dispatcher; no asyncio dependency, background UI thread or fake focus state.
    Cleanup in finally must be synchronous so cancellation can release guards.
    """
    from PyQt5 import QtCore, QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    app.setQuitOnLastWindowClosed(False)
    outcome = [1]
    iterator = [None]
    finished = [False]

    def close_task():
        if iterator[0] is not None:
            iterator[0].close()

    def failure(error):
        finished[0] = True
        try:
            close_task()
        except BaseException:
            traceback.print_exc()
        if on_failure is not None:
            try:
                on_failure(error)
            except BaseException:
                traceback.print_exc()
        traceback.print_exception(type(error), error, error.__traceback__)
        app.exit(1)

    def success():
        finished[0] = True
        outcome[0] = 0
        app.exit(0)

    def advance():
        if finished[0]:
            return
        try:
            delay = next(iterator[0])
            if not isinstance(delay, int) or delay < 0:
                raise TypeError('Native validation must yield a nonnegative Qt timer delay')
        except StopIteration:
            success()
        except BaseException as error:
            failure(error)
        else:
            QtCore.QTimer.singleShot(delay, advance)

    def start():
        try:
            value = callback()
            if inspect.isawaitable(value):
                iterator[0] = value.__await__()
                advance()
            else:
                success()
        except BaseException as error:
            failure(error)

    faulthandler.dump_traceback_later(timeout_seconds, exit=True)
    QtCore.QTimer.singleShot(0, start)
    try:
        loop_result = app.exec_()
    finally:
        faulthandler.cancel_dump_traceback_later()
        if not finished[0]:
            failure(RuntimeError('Qt event loop ended before validation completed'))
        else:
            close_task()
    return outcome[0] or loop_result
