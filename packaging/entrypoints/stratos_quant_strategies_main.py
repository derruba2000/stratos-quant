from multiprocessing import freeze_support

from stratos_quant.batch import main


if __name__ == "__main__":
    freeze_support()
    main()
