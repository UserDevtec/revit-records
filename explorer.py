"""Command-line entry point for revit_records.desktop.explorer."""

from revit_records.desktop.explorer import main, decode

__all__ = ["decode", "main"]

if __name__ == "__main__":
    main()
