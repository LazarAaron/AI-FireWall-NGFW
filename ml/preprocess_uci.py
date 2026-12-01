"""
Stage 1 (UCI Internet Firewall Data) Preprocessing Pipeline.

Implements Sections 2.1, 2.2, and 4.2 of SPEC.md:
1. Load data/raw/log2.csv and audit shape, data types, and missing values.
2. Report 'Action' class distribution before and after deduplication.
3. Rename columns to clean snake_case identifiers.
4. Engineer 4 attack-aware behavioral features.
5. Perform a leakage-free stratified 80/20 train/test split (random_state=42).
6. Save uci_train.csv and uci_test.csv into ml/artifacts/.
"""

from pathlib import Path
import pandas as pd
from sklearn.model_selection import train_test_split


# Resolve paths relative to the project root (parent of ml/)
PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DATA_PATH = PROJECT_ROOT / "data" / "raw" / "log2.csv"
ARTIFACTS_DIR = PROJECT_ROOT / "ml" / "artifacts"

# Explicit mapping from raw UCI column names to safe snake_case names
COLUMN_RENAME_MAP = {
    "Source Port": "source_port",
    "Destination Port": "destination_port",
    "NAT Source Port": "nat_source_port",
    "NAT Destination Port": "nat_destination_port",
    "Bytes": "bytes",
    "Bytes Sent": "bytes_sent",
    "Bytes Received": "bytes_received",
    "Packets": "packets",
    "pkts_sent": "pkts_sent",
    "pkts_received": "pkts_received",
    "Elapsed Time (sec)": "elapsed_time_sec",
    "Action": "action",
}


def print_class_distribution(series: pd.Series, title: str) -> None:
    """Print raw counts and percentage shares for the target class."""
    counts = series.value_counts()
    shares = series.value_counts(normalize=True) * 100
    print(f"\n--- {title} (Total: {len(series):,}) ---")
    for label, count in counts.items():
        print(f"  {label:<12}: {count:>6,} ({shares[label]:5.2f}%)")


def engineer_behavioral_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Create the 4 derived behavioral features from Section 4.2 of SPEC.md.
    Small stabilizing constants prevent division by zero on zero-byte/zero-duration flows.
    """
    df = df.copy()

    # 1. Outbound Asymmetry: high values over 443/80 signal potential data exfiltration
    df["Byte_Ratio"] = df["bytes_sent"] / (df["bytes_received"] + 1)

    # 2. Packet Density: low values with high packet rate point to header-only SYN/DoS floods
    df["Bytes_Per_Packet"] = df["bytes"] / (df["packets"] + 1e-6)

    # 3. Burst Velocity: captures rapid packet bursts in near-zero elapsed time
    df["Packets_Per_Sec"] = df["packets"] / (df["elapsed_time_sec"] + 1e-3)

    # 4. Translation Anomaly: 1 if NAT destination port is 0 (blocked) or differs from destination port
    df["NAT_Mismatch"] = (
        (df["nat_destination_port"] == 0)
        | (df["nat_destination_port"] != df["destination_port"])
    ).astype(int)

    return df


def main() -> None:
    if not RAW_DATA_PATH.exists():
        raise FileNotFoundError(
            f"Dataset not found at {RAW_DATA_PATH}. "
            "Please download log2.csv from UCI (ID 542) into data/raw/."
        )

    # 1. Load raw UCI firewall log dataset
    df = pd.read_csv(RAW_DATA_PATH)
    df.columns = df.columns.str.strip()

    print("=== UCI Internet Firewall Data Audit ===")
    print(f"Shape: {df.shape[0]:,} rows x {df.shape[1]} columns")
    print("\nColumn Data Types:")
    print(df.dtypes.to_string())
    print("\nMissing Values per Column:")
    print(df.isna().sum().to_string())

    # Clean whitespace on the target label before counting or deduplicating
    df["Action"] = df["Action"].astype(str).str.strip()

    # 2. Print class counts BEFORE removing exact duplicate rows
    print_class_distribution(df["Action"], "Action Class Counts BEFORE Deduplication")

    # Drop exact duplicate rows to prevent identical probe logs leaking across train/test splits
    duplicates_removed = df.duplicated().sum()
    df = df.drop_duplicates().reset_index(drop=True)
    print(f"\nRemoved {duplicates_removed:,} exact duplicate rows.")

    # Print class counts AFTER removing duplicate rows
    print_class_distribution(df["Action"], "Action Class Counts AFTER Deduplication")

    # 3. Rename columns to safe snake_case names
    df = df.rename(columns=COLUMN_RENAME_MAP)

    # 4. Engineer the 4 attack-aware behavioral features
    df = engineer_behavioral_features(df)

    # 5. Stratified 80/20 train/test split BEFORE any SMOTE or resampling
    train_df, test_df = train_test_split(
        df,
        test_size=0.20,
        random_state=42,
        stratify=df["action"],
    )

    print_class_distribution(train_df["action"], "Train Split (80%) Action Counts")
    print_class_distribution(test_df["action"], "Test Split (20%) Action Counts")

    # 6. Save clean splits to ml/artifacts/
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    train_path = ARTIFACTS_DIR / "uci_train.csv"
    test_path = ARTIFACTS_DIR / "uci_test.csv"

    train_df.to_csv(train_path, index=False)
    test_df.to_csv(test_path, index=False)

    print(f"\nSaved training split ({len(train_df):,} rows) -> {train_path}")
    print(f"Saved testing split  ({len(test_df):,} rows) -> {test_path}")


if __name__ == "__main__":
    main()
