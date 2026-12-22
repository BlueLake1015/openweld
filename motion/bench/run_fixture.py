"""Print HAL commands for a fresh, isolated simulation interpreter on stdout."""

import argparse
import time
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skew", action="store_true")
    args = parser.parse_args()
    print(Path(__file__).with_name("fixture.hal").read_text())
    if args.skew:
        print("setp ow-fixture.inject-skew true")
    print("start", flush=True)
    time.sleep(1 if args.skew else 44)
    print("stop\nshow thread\nshow pin ow-shadow")
    print("unloadrt ow_shadow\nunloadrt ow_fixture\nunloadrt threads")


if __name__ == "__main__":
    main()
