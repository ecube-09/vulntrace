"""Container entry point: receive only the committed files and execute one exact node."""
import os
from pathlib import Path
import sys
import tarfile

import pytest


class SingleCheck:
    def __init__(self, node):
        self.node = node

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
    code = pytest.main(["-c", "/dev/null", "--rootdir=.", "-p", "no:cacheprovider",
                        "--junitxml=" + str(report), "--", "./" + node], plugins=[SingleCheck(node)])
    if report.is_file() and report.stat().st_size <= 262144:
        with os.fdopen(output, "wb") as stream:
            stream.write(report.read_bytes()[:262145])
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
