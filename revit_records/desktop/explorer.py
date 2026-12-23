"""Open a trusted local Revit document and display the standalone report."""

from pathlib import Path
import sys
import webbrowser
from revit_records.reader import run


def decode(source):
    source = source.resolve()
    if not source.is_file() or source.suffix.lower() not in (".rvt", ".rfa"):
        raise ValueError("Select an RVT or RFA file.")
    folder = source.with_name(source.name + ".report")
    n = 1
    while folder.exists():
        n += 1
        folder = source.with_name(source.name + ".report-" + str(n))
    run(source, folder, archive_raw=True)
    return folder / "webgl.html"


def main():
    if sys.argv[1:] == ["--web"]:
        from revit_records.desktop.webapp import serve

        serve()
    elif len(sys.argv) == 4 and sys.argv[1] == "--cad":
        from revit_records.cad.ocs_bridge import export_dwg

        export_dwg(Path(sys.argv[2]), Path(sys.argv[3]))
    elif len(sys.argv) == 4 and sys.argv[1] == "--export":
        run(Path(sys.argv[2]), Path(sys.argv[3]), archive_raw=True)
    else:
        import tkinter as tk
        from tkinter import filedialog, messagebox

        root = tk.Tk()
        root.withdraw()
        selected = (
            sys.argv[1]
            if len(sys.argv) > 1
            else filedialog.askopenfilename(
                title="Choose a trusted Revit file to read offline",
                filetypes=[("Revit files", "*.rvt *.rfa")],
            )
        )
        if selected:
            try:
                root.title("Revit Records")
                tk.Label(
                    root,
                    text="Reading local records and building the 3D view...",
                    padx=28,
                    pady=25,
                ).pack()
                root.deiconify()
                root.update()
                page = decode(Path(selected))
                root.withdraw()
                if not webbrowser.open(page.as_uri()):
                    messagebox.showinfo("Open this local report", str(page))
            except Exception as exc:
                root.withdraw()
                messagebox.showerror("Could not read the file", str(exc))
        root.destroy()


if __name__ == "__main__":
    main()
