"""
Monitor the data rebuild progress in real-time.
Shows: files downloaded, avg rows, any errors, ETA
"""

import os
import sys
import time
import glob
import subprocess
from datetime import datetime

def monitor():
    csv_dir = "E:/CODE/trading/raw_stock_data"

    print("================================")
    print("  DATA REBUILD MONITOR")
    print("================================")
    print()

    start_time = time.time()

    while True:
        # Check if directory exists
        if not os.path.exists(csv_dir):
            print("⚠️  raw_stock_data directory not found yet")
            time.sleep(5)
            continue

        # Count files
        files = glob.glob(os.path.join(csv_dir, "*.csv"))
        file_count = len(files)

        if file_count == 0:
            print("⏳ Waiting for downloads to start...")
            time.sleep(5)
            continue

        # Check expected total
        # Could be csi300 (~300) or etf (~1400) depending on pool
        expected = 300  # CSI300

        # Calculate stats
        total_rows = 0
        row_counts = []
        for f in files:
            try:
                with open(f, 'r', encoding='utf-8', errors='ignore') as fp:
                    lines = sum(1 for _ in fp)
                    total_rows += lines
                    row_counts.append(lines)
            except:
                pass

        if row_counts:
            avg_rows = total_rows / len(row_counts)
            min_rows = min(row_counts)
            max_rows = max(row_counts)
            median_rows = sorted(row_counts)[len(row_counts)//2]
        else:
            avg_rows = min_rows = max_rows = median_rows = 0

        # Progress percentage
        pct = min(100, (file_count / expected) * 100)

        # Elapsed time
        elapsed = time.time() - start_time
        if file_count > 1 and elapsed > 10:
            files_per_sec = (file_count - 1) / elapsed  # approximate
            remaining = expected - file_count
            if files_per_sec > 0:
                eta_sec = remaining / files_per_sec
                eta = f"{int(eta_sec//60)}m {int(eta_sec%60)}s"
            else:
                eta = "calculating..."
        else:
            eta = "?"

        # Clear screen and print
        os.system('cls' if os.name == 'nt' else 'clear')
        print("================================")
        print("  DATA REBUILD MONITOR")
        print("================================")
        print(f"Start time: {datetime.fromtimestamp(start_time).strftime('%H:%M:%S')}")
        print(f"Elapsed: {int(elapsed//60)}m {int(elapsed%60)}s")
        print()
        print(f"📊 Progress: {file_count}/{expected} files ({pct:.1f}%)")
        print(f"⏱️  ETA: {eta}")
        print()
        print(f"📈 Data Quality:")
        print(f"   Total rows: {total_rows:,}")
        print(f"   Avg rows/file: {avg_rows:.0f}")
        print(f"   Median: {median_rows}")
        print(f"   Min: {min_rows}")
        print(f"   Max: {max_rows}")
        print()
        print(f"🎯 Target: >1000 rows/file (full history)")
        print()

        # Check for problematic files
        problematic = [f for f in row_counts if f < 500]
        if problematic:
            print(f"⚠️  Files with <500 rows: {len(problematic)}/{file_count}")
        else:
            print("✅ All files have adequate row count!")

        # Check for completion
        if file_count >= expected:
            print("\n✅ DOWNLOAD PHASE COMPLETE!")
            print(f"Total time: {int(elapsed//60)}m {int(elapsed%60)}s")
            print("Now converting to Qlib CSV format...")
            break

        time.sleep(5)

if __name__ == "__main__":
    monitor()
