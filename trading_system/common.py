"""
Common Utilities

Logging setup, directory helpers, shared paths.
"""

import logging
import os
from datetime import datetime
from pathlib import Path


# Project root
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Standard directories
LOG_DIR = PROJECT_ROOT / "log"
EXPERIMENT_STORE = PROJECT_ROOT / "experiment_store"  # 统一实验存储（包含 reports）
REPORT_DIR = EXPERIMENT_STORE / "reports"  # 向后兼容：reports 作为 experiment_store 的子目录
FACTOR_STORE = PROJECT_ROOT / "factor_store"
MODEL_STORE = PROJECT_ROOT / "model_store"


def ensure_dirs(*dirs):
    """Create directories if they don't exist."""
    for d in dirs:
        os.makedirs(d, exist_ok=True)


def ensure_standard_dirs():
    """Create standard log/report/store directories."""
    ensure_dirs(LOG_DIR, EXPERIMENT_STORE, REPORT_DIR, FACTOR_STORE, MODEL_STORE)


__all__ = ["LOG_DIR", "REPORT_DIR", "EXPERIMENT_STORE", "FACTOR_STORE", "MODEL_STORE",
           "PROJECT_ROOT", "setup_logger", "log_section", "log_step", "log_result", "log_table"]


# ============================================================================
# Logging
# ============================================================================

def setup_logger(name: str, log_file: str = None) -> logging.Logger:
    """
    Set up a logger that outputs to both file and console.

    Args:
        name: Logger name, e.g. "factor_eval", "train"
        log_file: Path for file log. Auto-generates timestamp-based name if None.

    Returns:
        Configured logger.
    """
    ensure_standard_dirs()
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)

    # Console — concise
    console = logging.StreamHandler()
    console.setLevel(logging.INFO)
    console.setFormatter(logging.Formatter("%(message)s", datefmt="%H:%M:%S"))
    logger.addHandler(console)

    # File — detailed
    if log_file is None:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        log_file = LOG_DIR / f"{name}_{ts}.log"
    else:
        log_file = Path(log_file)
        ensure_dirs(log_file.parent)

    fh = logging.FileHandler(log_file, encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S"
    ))
    logger.addHandler(fh)

    return logger


def log_section(logger, title, char="="):
    logger.info(f"{char * 60}\n{title}\n{char * 60}")


def log_step(logger, step, detail=""):
    msg = f"  >> {step}"
    if detail:
        msg += f"  ({detail})"
    logger.info(msg)


def log_result(logger, key, value):
    logger.info(f"     {key}: {value}")


def log_table(logger, headers, rows):
    col_widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            col_widths[i] = max(col_widths[i], len(str(cell)))
    header_line = " | ".join(f"{h:<{col_widths[i]}}" for i, h in enumerate(headers))
    sep = "-+-".join("-" * col_widths[i] for i in range(len(headers)))
    logger.info(f"  {sep}")
    logger.info(f"  {header_line}")
    logger.info(f"  {sep}")
    for row in rows:
        row_line = " | ".join(f"{str(cell):<{col_widths[i]}}" for i, cell in enumerate(row))
        logger.info(f"  {row_line}")
    logger.info(f"  {sep}")
