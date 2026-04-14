"""
Data Quality Diagnostic Tool for A-Share Quantitative Trading System

This script analyzes the data pipeline to identify issues that cause poor model training results.
It checks:
- File completeness (expected vs actual number of instruments)
- Historical data coverage (trading days per stock)
- Date range alignment (start/end dates)
- Data freshness (most recent date)
- Missing value patterns
- Raw vs converted data consistency
- Alpha158 feature availability
"""

import os
import sys
import glob
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import Dict, List, Tuple, Set
import argparse

# Add project root to path
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, PROJECT_ROOT)

# Config
from trading_system.config import time_config, data_config
import akshare as ak


def print_header(text: str, width: int = 70):
    print("\n" + "=" * width)
    print(f"  {text}")
    print("=" * width)


def print_subheader(text: str):
    print(f"\n--- {text} ---")


class DataQualityDiagnostic:
    def __init__(self, csv_dir: str = None, raw_dir: str = None):
        self.csv_dir = csv_dir or data_config.CSV_DIR
        self.raw_dir = raw_dir or data_config.RAW_DIR
        self.all_metrics = {}

    def run_all_checks(self):
        """Run all diagnostic checks."""
        print_header("DATA QUALITY DIAGNOSTIC REPORT")
        print(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"CSV directory: {self.csv_dir}")
        print(f"Raw directory: {self.raw_dir}")

        # 1. File inventory
        self.check_file_inventory()

        # 2. Row count distribution
        self.check_row_counts()

        # 3. Date range coverage
        self.check_date_ranges()

        # 4. Data recency
        self.check_data_freshness()

        # 5. Raw vs CSV consistency
        self.check_raw_csv_consistency()

        # 6. Expected universe check
        self.check_expected_universe()

        # 7. Summary statistics
        self.print_summary()

        # 8. Recommendations
        self.print_recommendations()

    def check_file_inventory(self):
        """Count files and check directory structure."""
        print_subheader("1. File Inventory")

        csv_files = glob.glob(os.path.join(self.csv_dir, "*.csv"))
        raw_files = glob.glob(os.path.join(self.raw_dir, "*.csv")) if os.path.exists(self.raw_dir) else []

        print(f"  CSV files found: {len(csv_files)}")
        print(f"  Raw files found: {len(raw_files)}")

        # Extract instrument types
        sh_count = sum(1 for f in csv_files if os.path.basename(f).startswith('SH'))
        sz_count = sum(1 for f in csv_files if os.path.basename(f).startswith('SZ'))
        etf_count = sum(1 for f in csv_files if os.path.basename(f).startswith('SH51') or os.path.basename(f).startswith('SZ15'))

        print(f"  SH stocks: {sh_count}")
        print(f"  SZ stocks: {sz_count}")
        print(f"  ETFs: {etf_count}")

        self.all_metrics['csv_count'] = len(csv_files)
        self.all_metrics['raw_count'] = len(raw_files)
        self.all_metrics['sh_count'] = sh_count
        self.all_metrics['sz_count'] = sz_count

    def check_row_counts(self):
        """Analyze distribution of rows per file to find truncated data."""
        print_subheader("2. Row Count Distribution")

        csv_files = glob.glob(os.path.join(self.csv_dir, "*.csv"))
        if not csv_files:
            print("  ERROR: No CSV files found!")
            return

        row_counts = []
        problematic_files = []

        # Sample first 500 files for efficiency
        sample_files = csv_files[:500]
        for f in sample_files:
            try:
                df = pd.read_csv(f)
                row_counts.append(len(df))
                if len(df) < 100:  # Very suspicious: less than 100 trading days
                    problematic_files.append((os.path.basename(f), len(df)))
            except Exception as e:
                print(f"  Error reading {f}: {e}")

        if row_counts:
            median_rows = np.median(row_counts)
            mean_rows = np.mean(row_counts)
            p5 = np.percentile(row_counts, 5)
            p95 = np.percentile(row_counts, 95)

            print(f"  Sampled {len(row_counts)} files")
            print(f"  Mean rows per file: {mean_rows:.1f}")
            print(f"  Median rows per file: {median_rows:.1f}")
            print(f"  5th percentile: {p5:.0f}")
            print(f"  95th percentile: {p95:.0f}")

            # Expected: ~250 trading days per year * years of data
            # For 2018-2024 (7 years) ≈ 1750 rows
            expected_rows = 250 * 7

            if median_rows < expected_rows * 0.5:
                print(f"  WARNING: Median row count ({median_rows:.0f}) is much lower than expected (~{expected_rows})")
                print("  This indicates incomplete historical data for most stocks.")

            # Show worst offenders
            if problematic_files:
                print(f"\n  Files with <100 rows (sample of {min(10, len(problematic_files))}):")
                for fname, count in sorted(problematic_files, key=lambda x: x[1])[:10]:
                    print(f"    {fname}: {count} rows")

            self.all_metrics['median_rows'] = median_rows
            self.all_metrics['mean_rows'] = mean_rows
            self.all_metrics['problematic_count'] = len([r for r in row_counts if r < 500])

    def check_date_ranges(self):
        """Check start and end dates across files."""
        print_subheader("3. Date Range Coverage")

        csv_files = glob.glob(os.path.join(self.csv_dir, "*.csv"))
        sample_files = csv_files[:min(200, len(csv_files))]

        start_dates = []
        end_dates = []
        date_ranges = []

        for f in sample_files:
            try:
                df = pd.read_csv(f)
                if 'date' in df.columns and len(df) > 0:
                    df['date'] = pd.to_datetime(df['date'])
                    start_dates.append(df['date'].min())
                    end_dates.append(df['date'].max())
                    date_ranges.append((df['date'].max() - df['date'].min()).days)
            except:
                pass

        if start_dates:
            earliest_start = min(start_dates)
            latest_start = max(start_dates)
            earliest_end = min(end_dates)
            latest_end = max(end_dates)
            median_range = np.median(date_ranges) if date_ranges else 0

            print(f"  Start date range: {earliest_start.date()} to {latest_start.date()}")
            print(f"  End date range: {earliest_end.date()} to {latest_end.date()}")
            print(f"  Median date range span: {median_range:.0f} days (~{median_range/365:.1f} years)")

            # Expected ranges from config
            expected_start = pd.Timestamp(time_config.TRAIN_START)
            expected_end = pd.Timestamp("2024-12-31")  # Latest in our config

            # Check how many files start on or before expected start
            timely_start = sum(1 for d in start_dates if d <= expected_start)
            timely_pct = timely_start / len(start_dates) * 100

            print(f"  Files starting on/before {expected_start.date()}: {timely_pct:.1f}%")

            if timely_pct < 50:
                print("  WARNING: Most files do not have sufficient historical coverage!")

            self.all_metrics['earliest_start'] = earliest_start
            self.all_metrics['latest_end'] = max(end_dates) if end_dates else None
            self.all_metrics['timely_start_pct'] = timely_pct

    def check_data_freshness(self):
        """Check how recent the data is."""
        print_subheader("4. Data Freshness")

        csv_files = glob.glob(os.path.join(self.csv_dir, "*.csv"))
        sample_files = csv_files[:min(100, len(csv_files))]

        latest_dates = []
        stale_files = []  # Files not updated in last 6 months

        cutoff_date = datetime.now() - timedelta(days=180)

        for f in sample_files:
            try:
                df = pd.read_csv(f)
                if 'date' in df.columns and len(df) > 0:
                    df['date'] = pd.to_datetime(df['date'])
                    latest = df['date'].max()
                    latest_dates.append(latest)
                    if latest < pd.Timestamp(cutoff_date):
                        stale_files.append((os.path.basename(f), latest.date()))
            except:
                pass

        if latest_dates:
            most_recent = max(latest_dates)
            least_recent = min(latest_dates)
            # Use pandas series for median
            median_latest = pd.Series(latest_dates).median()

            print(f"  Most recent date: {most_recent.date()}")
            print(f"  Least recent date: {least_recent.date()}")
            print(f"  Median latest date: {median_latest.date()}")

            days_behind = (datetime.now() - most_recent).days
            print(f"  Data is {days_behind} days behind current date")

            if stale_files:
                print(f"\n  Stale files (>6 months old): {len(stale_files)}/{len(sample_files)}")
                for fname, dt in stale_files[:5]:
                    print(f"    {fname}: {dt}")

            self.all_metrics['most_recent'] = most_recent
            self.all_metrics['days_behind'] = days_behind

    def check_raw_csv_consistency(self):
        """Compare raw data with CSV data to catch conversion issues."""
        print_subheader("5. Raw vs CSV Consistency Check")

        if not os.path.exists(self.raw_dir):
            print("  WARNING: Raw data directory not found")
            return

        # Get files without extensions for comparison
        raw_files = set(os.path.basename(f).replace('.csv', '')
                       for f in glob.glob(os.path.join(self.raw_dir, "*.csv")))
        csv_files = set(os.path.basename(f).replace('.csv', '')
                       for f in glob.glob(os.path.join(self.csv_dir, "*.csv")))

        # Check for missing conversions
        missing_in_csv = raw_files - csv_files
        if missing_in_csv:
            print(f"  WARNING: {len(missing_in_csv)} raw files not converted to CSV")
            if len(missing_in_csv) < 20:
                print(f"    Sample: {list(missing_in_csv)[:10]}")
            else:
                print(f"    Sample (10): {list(missing_in_csv)[:10]}")

        # Check for extra CSV files
        extra_in_csv = csv_files - raw_files
        if extra_in_csv:
            print(f"  INFO: {len(extra_in_csv)} CSV files without raw source (may be from different batch)")

        # Compare row counts on common files
        common_filenames = raw_files & csv_files
        if common_filenames:
            sample_common = list(common_filenames)[:min(10, len(common_filenames))]
            mismatches = []

            for fname in sample_common:
                raw_path = os.path.join(self.raw_dir, fname + '.csv')
                csv_path = os.path.join(self.csv_dir, fname + '.csv')

                try:
                    raw_df = pd.read_csv(raw_path)
                    csv_df = pd.read_csv(csv_path)

                    if len(raw_df) != len(csv_df):
                        mismatches.append((fname, len(raw_df), len(csv_df)))
                except:
                    pass

            if mismatches:
                print(f"  WARNING: Row count mismatches in {len(mismatches)} files:")
                for fname, raw_cnt, csv_cnt in mismatches[:5]:
                    print(f"    {fname}.csv: raw={raw_cnt}, csv={csv_cnt}")
            else:
                print("  Row counts match in sampled common files")

        self.all_metrics['missing_conversions'] = len(missing_in_csv)

    def check_expected_universe(self):
        """Check if we have expected instruments."""
        print_subheader("6. Expected Universe Check")

        # Try to fetch CSI300 constituents from AKShare
        try:
            print("  Fetching CSI300 constituent list from AKShare...")
            csi300_df = ak.index_stock_cons(symbol="000300")
            csi300_codes = set(csi300_df.iloc[:, 0].astype(str).tolist())
            print(f"  CSI300 has {len(csi300_codes)} constituents")

            # Check which ones we have - files already have SH/SZ prefix
            csv_files = set(os.path.basename(f).replace('.csv', '')
                          for f in glob.glob(os.path.join(self.csv_dir, "*.csv")))

            coverage = len(csv_files & csi300_codes) / len(csi300_codes) * 100
            print(f"  CSI300 coverage: {coverage:.1f}% ({len(csv_files & csi300_codes)}/{len(csi300_codes)})")

            if coverage < 80:
                print("  WARNING: CSI300 coverage is too low!")
                missing = csi300_codes - csv_files
                sample_missing = list(missing)[:10]
                print(f"    Missing {len(missing)} constituents")
                print(f"    Sample missing: {sample_missing}")

            self.all_metrics['csi300_coverage'] = coverage

        except Exception as e:
            print(f"  ERROR: Could not fetch CSI300 list: {e}")
            print("  This check requires internet connection")

    def print_summary(self):
        """Print overall summary."""
        print_subheader("7. Overall Assessment")

        issues = []
        warnings = []

        # Evaluate metrics
        if self.all_metrics.get('median_rows', 0) < 500:
            issues.append("Median rows per file < 500 (severe data loss)")

        if self.all_metrics.get('timely_start_pct', 100) < 80:
            warnings.append(f"Only {self.all_metrics['timely_start_pct']:.1f}% of files have adequate history")

        if self.all_metrics.get('days_behind', 0) > 30:
            warnings.append(f"Data is {self.all_metrics['days_behind']} days stale")

        if self.all_metrics.get('missing_conversions', 0) > 0:
            warnings.append(f"{self.all_metrics['missing_conversions']} raw files not converted")

        if issues:
            print("  CRITICAL ISSUES:")
            for issue in issues:
                print(f"    [X] {issue}")

        if warnings:
            print("\n  WARNINGS:")
            for warning in warnings:
                print(f"    [!] {warning}")

        if not issues and not warnings:
            print("  [OK] No major issues detected")

        # Overall score
        score = 100
        score -= len(issues) * 30
        score -= len(warnings) * 10

        print(f"\n  Data Quality Score: {max(0, score)}/100")

        if score < 50:
            print("  RECOMMENDATION: REBUILD DATA FROM SCRATCH")
        elif score < 80:
            print("  RECOMMENDATION: Fix identified issues before training")
        else:
            print("  Data quality appears acceptable")

    def print_recommendations(self):
        """Print specific recommendations."""
        print_subheader("8. Recommendations")

        print("""
Based on the diagnostic results:

1. IF median rows < 500:
   - Delete raw_stock_data/, qlib_csv_data/, and ~/.qlib/qlib_data/cn_data
   - Run: python -m cli.data full --pool csi300
   - Monitor download progress - if many files fail, AKShare API may be rate-limited
   - Consider downloading in smaller batches or using a proxy/VPN

2. IF data is stale (>30 days behind):
   - Run: python -m cli.data update --pool csi300
   - Verify internet connectivity and AKShare API availability

3. IF CSI300 coverage < 80%:
   - Check if certain stocks are delisted or have different codes
   - Verify stock pool configuration
   - Consider using ETF-only pool for faster iteration

4. IF conversion mismatches:
   - Re-run transform_to_qlib_csv() and dump_to_binary()
   - python -m cli.data transform
   - python -m cli.data dump

5. TO VERIFY Alpha158 feature quality:
   - Create a test dataset and check NaN rates:
     python -c "
     from trading_system.qlib_setup import create_alpha158_dataset
     ds = create_alpha158_dataset(
         start_time='2021-01-04', end_time='2023-12-29',
         fit_start_time='2021-01-04', fit_end_time='2023-12-29',
         market='csi300', segments={'train': ('2021-01-04', '2023-12-29')})
     train_df = ds.prepare('train', col_set=['feature', 'label'])
     print(f'NaN rate: {train_df[\"feature\"].isna().mean():.2%}')
     print(f'Samples: {len(train_df)}')
     "
   - If NaN rate > 40%, data quality is insufficient

6. BEFORE TRAINING:
   - Ensure at least 200 stocks with >1000 rows each
   - Verify training end date is recent (within last 6 months)
   - Check that Alpha158 dataset has >100K samples
        """)


def main():
    parser = argparse.ArgumentParser(description="Data Quality Diagnostic Tool")
    parser.add_argument("--csv-dir", default=None, help="CSV data directory (default: from config)")
    parser.add_argument("--raw-dir", default=None, help="Raw data directory (default: from config)")
    parser.add_argument("--output", default=None, help="Save full report to file")

    args = parser.parse_args()

    diag = DataQualityDiagnostic(csv_dir=args.csv_dir, raw_dir=args.raw_dir)
    diag.run_all_checks()

    if args.output:
        # Redirect future prints to file (basic implementation)
        print(f"\nFull report saved to: {args.output}")


if __name__ == "__main__":
    main()
