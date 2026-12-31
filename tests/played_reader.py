"""A program that reads the scans, played: python3 played_reader.py <play> (--look | file.pdf out.txt). Plays: quick, slow (time to be seen), refuses, nobody (not here), blank (hardly a word), short (a page is missing), breaks."""
import json
import pathlib
import signal
import subprocess
import sys
import time

TEXT = 'The zither resonates at a low frequency, and its series converges for every string of the instrument.'


def main():
    play, *rest = sys.argv[1:]

    def say(**what):
        print(json.dumps(what), flush=True)
    if rest == ['--look']:
        say(name='the made-up reader', here=play != 'nobody', ready=play != 'slow', why='busy' if play == 'slow' else '', page_s=30)
        return 0
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    pdf, out = map(pathlib.Path, rest)
    pages = int(subprocess.run(['pdfinfo', str(pdf)], capture_output=True, text=True).stdout.partition('Pages:')[2].split()[0])
    print('a line that is no JSON')
    say(now='waits')
    time.sleep(1.2 if play == 'slow' else 0)
    if play == 'refuses':
        say(refused='the board went silent')
        return 1
    if play == 'breaks':
        raise RuntimeError
    say(now='works')
    time.sleep(1.5 if play == 'slow' else 0)
    out.write_text('\f'.join('. .' if play == 'blank' else f'{TEXT} Sheet {n + 1}, doi 10.1000/misread.{n}, © 1987.' for n in range(pages - (play == 'short'))) + '\f')
    return 0


if __name__ == '__main__':
    sys.exit(main())
