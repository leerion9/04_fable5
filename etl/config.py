"""경로 및 상수 설정."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_ARCHIVE = Path(r"c:\cursor\00_archive\data\naver_daily_archive")
MERGED_DIR = DATA_ARCHIVE / "merged"
FEATURES_DIR = DATA_ARCHIVE / "features"

OUTPUT_DIR = PROJECT_ROOT / "data"
REPORTS_DIR = PROJECT_ROOT / "reports"

PANEL_BASE_PATH = OUTPUT_DIR / "panel_base.parquet"
PANEL_FEATURES_PATH = OUTPUT_DIR / "panel_features.parquet"
VALIDATION_REPORT_PATH = REPORTS_DIR / "phase1_validation.txt"

PRICE_LIMIT = 0.30
CORP_ACTION_WINDOW = 60
MIN_TRADING_VALUE = 3_000_000_000
MIN_PRICE = 1000
MIN_LISTING_DAYS = 120
MCAP_TOP_PCT = 0.30

INSAMPLE_END = 20231231
