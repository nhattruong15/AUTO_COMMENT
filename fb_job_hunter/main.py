"""Application entrypoint for FB Job Hunter."""

from ui.app_gui import AppGUI


def main() -> None:
    app = AppGUI()
    app.mainloop()


if __name__ == "__main__":
    main()
