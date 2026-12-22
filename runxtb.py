from gauxtb.api import GauXTB
import sys


def main():
    if len(sys.argv) < 3:
        print("Usage: python runxtb.py <layer> <input_file> ...", file=sys.stderr)
        sys.exit(1)
    gauxtb = GauXTB(name=sys.argv[2])
    gauxtb.run()


if __name__ == "__main__":
    main()
