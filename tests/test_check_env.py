import sys
from importlib.metadata import version, PackageNotFoundError

packages = [
    "numpy",
    "pandas",
    "scipy",
    "scikit-learn",
    "matplotlib",
    "seaborn",
    "mlxtend",
    "geopandas",
    "folium",
    "requests",
    "pyarrow",
    "jupyterlab",
    "openpyxl",
    "python-dotenv",
    "pytest",
]

def main():
    print("=" * 50)
    print("DM Final Project - Environment Check")
    print("=" * 50)
    print(f"Python: {sys.version.split()[0]}")
    print()

    success = True

    for package in packages:
        try:
            print(f"[OK] {package:<20} {version(package)}")
        except PackageNotFoundError:
            print(f"[FAIL] {package:<20} Not installed")
            success = False

    print("=" * 50)

    if success:
        print("Environment setup completed.")
    else:
        print("Environment setup failed.")
        sys.exit(1)


if __name__ == "__main__":
    main()
