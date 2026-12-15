"""Container entry point: receive only the committed files and execute one exact node."""
import os
import json
from pathlib import Path
import sys
import tarfile

import pytest


class SingleCheck:
    def __init__(self, node):
        self.node = node
        self.calls = {}
        self.limited = False
        self.profiled = False

    @staticmethod
    def location(code):
        path = code.co_filename
        if path.startswith("/tmp/source/") and not code.co_name.startswith("<"):
            return path[len("/tmp/source/"):], code.co_qualname.replace(".<locals>.", "."), code.co_firstlineno
        return None

    def profile(self, frame, event, arg):
        if event != "call" or frame.f_back is None:
            return
        caller = self.location(frame.f_back.f_code)
        callee = self.location(frame.f_code)
        if caller and callee:
            key = (caller, frame.f_back.f_lineno, callee)
            if key in self.calls or len(self.calls) < 256:
                self.calls[key] = self.calls.get(key, 0) + 1
            else:
                self.limited = True

    @pytest.hookimpl(hookwrapper=True)
    def pytest_runtest_call(self, item):
        previous = sys.getprofile()
        sys.setprofile(self.profile)
        try:
            yield
        finally:
            self.profiled = sys.getprofile() == self.profile
            sys.setprofile(previous)

    def trace(self):
        rows = []
        size = 0
        for (caller, line, callee), count in self.calls.items():
            row = [caller, line, callee, count]
            size += len(json.dumps(row)) + 2
            if size > 64000:
                self.limited = True
                break
            rows.append(row)
        return {"calls": rows, "limited": self.limited, "profiled": self.profiled}

    def pytest_collection_finish(self, session):
        if [item.nodeid for item in session.items] != [self.node]:
            raise pytest.UsageError("Selection did not resolve to exactly the reviewed node")

    @pytest.hookimpl(hookwrapper=True)
    def pytest_runtest_makereport(self, item, call):
        if call.when == "call" and call.excinfo:
            kind = "assertion" if isinstance(call.excinfo.value, AssertionError) else "other"
            item.user_properties.append(("vulntrace.call-exception", kind))
        yield


def main(node):
    work = Path("/tmp/source")
    work.mkdir()
    with tarfile.open(fileobj=sys.stdin.buffer, mode="r|") as archive:
        archive.extractall(work, filter="data")
    os.chdir(work)
    sys.path.insert(0, str(work))
    report = Path("/tmp/result.xml")
    # Only the result artifact crosses stdout. Pytest and repository output stay inside.
    output = os.dup(1)
    os.dup2(2, 1)
    plugin = SingleCheck(node)
    code = pytest.main(["-c", "/dev/null", "--rootdir=.", "-p", "no:cacheprovider",
                         "--junitxml=" + str(report), "--", "./" + node], plugins=[plugin])
    if report.is_file() and report.stat().st_size <= 262144:
        with os.fdopen(output, "wb") as stream:
            stream.write(b"VT-DISPATCH/1\n" + json.dumps(plugin.trace()).encode("ascii") + b"\n")
            stream.write(report.read_bytes()[:262145])
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
