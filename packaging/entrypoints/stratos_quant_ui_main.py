from multiprocessing import freeze_support

from stratos_quant.ui.app import main


if __name__ == "__main__":
    freeze_support()
    main()
