"""Measure one native benchmark from a fresh interpreter, without importing the trainer."""

import json
import os
import subprocess
import sys
import tempfile


def main(command):
    # A Linux child's high-water mark can include the parent's RSS at fork,
    # even after exec. The launcher must stay smaller than the native process.
    with tempfile.TemporaryFile(mode='w+') as output:
        with subprocess.Popen(command, stdout=output) as child:
            _, status, usage = os.wait4(child.pid, 0)
            child.returncode = os.waitstatus_to_exitcode(status)
            if child.returncode:
                raise subprocess.CalledProcessError(child.returncode, command)
        output.seek(0)
        row = json.load(output)
    row['peak_rss_kib'] = usage.ru_maxrss // 1024 if sys.platform == 'darwin' else usage.ru_maxrss
    print(json.dumps(row))


if __name__ == '__main__':
    main(sys.argv[1:])
