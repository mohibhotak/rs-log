import os
import sys

# 2026-12-22 (MBH/Claude): GitHub startar schemalagda jobb flera timmar sent. Flera starttider per natt;
#   en start hoppar over jobbet om rs_stocks.csv redan bygger pa senaste avslutade session.
#   2026-12-22: skriver aven output/sector_breadth.csv (bredd per sektor), se sector_breadth.py.

def already_done():
   if os.environ.get("RS_SKIP_IF_DONE") != "1":
      return False
   import pandas as pd
   import rs_data
   p = os.path.join(rs_data.DIR, "output", "rs_stocks.csv")
   try:
      d = pd.read_csv(p, usecols=["PriceDate"])["PriceDate"]
   except (OSError, ValueError):
      return False
   want = rs_data.expected_session().isoformat()
   share = float((d == want).mean())
   print(f"rs_stocks.csv: {share:.0%} av raderna bygger pa {want}")
   return share >= 0.95

def main():
   if already_done():
      print("Redan klart for senaste sessionen -- hoppar over")
      return
   import rs_data
   import rs_ranking
   skipEnter = None if len(sys.argv) <= 1 else sys.argv[1]
   forceTDA = None if len(sys.argv) <= 2 else sys.argv[2]
   api_key = None if len(sys.argv) <= 3 else sys.argv[3]
   if api_key:
      rs_data.main(forceTDA=="true", api_key)
   else:
      rs_data.main(forceTDA=="true")
   rs_ranking.main(skipEnter=="true")
   try:
      import sector_breadth
      sector_breadth.main()
   except Exception as e:   # far aldrig stoppa RS-listan
      print(f"::warning::sector_breadth misslyckades: {e}")

if __name__ == "__main__":
   main()
