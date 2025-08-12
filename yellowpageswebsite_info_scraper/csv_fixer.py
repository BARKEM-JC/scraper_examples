import csv
import pandas as pd
import chardet
from pathlib import Path


def detect_encoding(file_path):
    """Detect file encoding"""
    with open(file_path, 'rb') as f:
        result = chardet.detect(f.read())
    return result['encoding']


def basic_csv_validation(file_path):
    """Check for basic CSV structural issues"""
    issues = []
    try:
        encoding = detect_encoding(file_path)
        with open(file_path, 'r', encoding=encoding) as f:
            reader = csv.reader(f)
            headers = next(reader)

            # Check for inconsistent column counts
            for i, row in enumerate(reader, 2):  # Start at line 2 (1-based)
                if len(row) != len(headers):
                    issues.append(f"Row {i}: Column count mismatch (expected {len(headers)}, got {len(row)})")

    except Exception as e:
        issues.append(f"Validation error: {str(e)}")

    return issues


def clean_csv(input_path, output_path=None):
    """
    Comprehensive CSV cleaning with:
    - Encoding normalization
    - Empty row removal
    - Basic standardization
    - Advanced cleaning with pandas
    """
    if not output_path:
        output_path = input_path.with_stem(f"{input_path.stem}_cleaned")

    # Step 1: Detect and handle encoding
    encoding = detect_encoding(input_path)

    # Step 2: Basic cleaning with csv module
    temp_path = input_path.with_stem(f"{input_path.stem}_temp")
    with open(input_path, 'r', encoding=encoding, newline='') as infile, \
            open(temp_path, 'w', encoding='utf-8', newline='') as outfile:

        reader = csv.reader(infile)
        writer = csv.writer(outfile)

        # Write headers
        headers = next(reader)
        writer.writerow(headers)

        # Remove empty rows and rows with mismatched columns
        for row in reader:
            if row and len(row) == len(headers):  # Only write non-empty, properly formatted rows
                writer.writerow(row)

    # Step 3: Advanced cleaning with pandas
    df = pd.read_csv(temp_path, encoding='utf-8')

    # Common fixes
    df = df.applymap(lambda x: x.strip() if isinstance(x, str) else x)  # Trim whitespace
    df = df.dropna(how='all')  # Remove completely empty rows
    df = df.fillna('')  # Replace remaining NaN with empty strings

    # Save cleaned file
    df.to_csv(output_path, index=False, encoding='utf-8')

    # Clean up temp file
    temp_path.unlink()

    return output_path


def main():
    file_path = Path(input("Enter CSV file path: ").strip('"'))

    print("\n=== Validation Results ===")
    issues = basic_csv_validation(file_path)
    if issues:
        print(f"Found {len(issues)} issues:")
        for issue in issues:
            print(f" - {issue}")
    else:
        print("No structural issues found")

    print("\nCleaning CSV...")
    cleaned_path = clean_csv(file_path)
    print(f"Cleaned file saved to: {cleaned_path}")


if __name__ == "__main__":
    main()
