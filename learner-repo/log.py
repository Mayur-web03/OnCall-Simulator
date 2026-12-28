import csv, sys
from datetime import datetime

note = " ".join(sys.argv[1:]).strip()
if not note:
    sys.exit('Usage: python log.py "what you did or saw"')

with open("incident-log.csv", "a", newline="", encoding="utf-8") as f:
    csv.writer(f).writerow([datetime.now().isoformat(timespec="seconds"), note])
print("Logged.")
