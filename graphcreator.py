import pandas as pd
import matplotlib.pyplot as plt


def graph():
    df = pd.read_csv('data/raw/AAPL.csv')
    df.plot(y="Open")
    plt.yscale('linear')
    plt.show()

if __name__ == '__main__':
    graph()
