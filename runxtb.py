from gauxtb.api import GauXTB
import sys

gauxtb = GauXTB(name=sys.argv[2])
gauxtb.run()