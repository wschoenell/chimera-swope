import os

import matplotlib.pyplot as plt
import numpy as np


def plot_calibrations(filename):
    step_size = filename.split("_")[1]
    data = np.loadtxt(filename, delimiter=",")[:-1]
    calibration_constant = abs(data[:, 1] - data[:, 2]) / abs(data[:, 0])

    plt.clf()
    plt.ion()
    encoder_ratio = data[:, 1] / data[:, 2]
    plt.plot(data[:, 1], encoder_ratio, ".")
    plt.xlabel("Aux position")
    plt.ylabel("Encoder ratio")
    plt.title(f"Calibration Plot for Step Size: {step_size}")
    plt.grid(True)
    plt.show()
    print(
        f"Average encoder ratio: {np.mean(calibration_constant)}, Standard deviation: {np.std(calibration_constant)}"
    )
    input("Press Enter to continue...")


if __name__ == "__main__":
    current_folder = "./"
    files = os.listdir(current_folder)

    for filename in files:
        if filename.endswith(".txt"):
            plot_calibrations(filename)
