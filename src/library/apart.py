"""The same index, brought up to date in a process of its own. Python runs one thread at a time: beside the server, the mending of a long book's text held a
search back for seconds.

The other side, `python3 -B -m library.apart`, is given the folders in one line of JSON; it says each progress in a line, then how it ended. When its input
is closed it stops where it is: by the wish to stop, or because the server died.
"""
from dataclasses import asdict
import json
import os
from pathlib import Path
import queue
import signal
import subprocess
import sys
import threading

from . import index
from .index import Busy, NoLibrary, NoPoppler, Report

REFUSALS = {kind.__name__: kind for kind in (Busy, NoLibrary, NoPoppler)}


class Index(index.Index):
    def update(self, progress=None, stop=None):
        said = queue.SimpleQueue()

        def listen():
            for line in other.stdout:
                said.put(json.loads(line))
            said.put(None)

        with subprocess.Popen([sys.executable, '-B', '-m', 'library.apart'], env={**os.environ, 'PYTHONPATH': str(Path(__file__).resolve().parents[1])},
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding='utf-8') as other:
            listener = threading.Thread(target=listen, daemon=True)
            listener.start()
            try:
                other.stdin.write(json.dumps([str(self.place), str(self.library or ''), list(self.left_out), [str(o) for o in self.others]]) + '\n')
                other.stdin.flush()
                while True:
                    if stop and stop():
                        other.stdin.close()
                    try:
                        told = said.get(timeout=0.2)
                    except queue.Empty:
                        continue
                    if told is None:
                        raise RuntimeError('The process of the update ended before its time.')
                    if 'report' in told:
                        return Report(**told['report'])
                    if 'refused' in told:
                        raise REFUSALS[told['refused']](told['why'])
                    if progress:
                        progress(told)
            finally:
                other.stdin.close()
                listener.join()


def main():
    signal.signal(signal.SIGINT, signal.SIG_IGN)            # Ctrl+C in the terminal is for the server, which stops this one
    place, library, left_out, others = json.loads(sys.stdin.readline())
    over = threading.Event()

    def until_closed():
        while os.read(0, 1):
            pass
        over.set()

    def say(what):
        print(json.dumps(what), flush=True)

    threading.Thread(target=until_closed, daemon=True).start()
    try:
        say({'report': asdict(index.Index(place, library, left_out, others).update(say, over.is_set))})
    except tuple(REFUSALS.values()) as refusal:
        say({'refused': type(refusal).__name__, 'why': str(refusal)})
    except BrokenPipeError:
        os._exit(0)                                         # the server was killed: nobody listens


if __name__ == '__main__':
    main()
