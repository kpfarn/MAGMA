import pandas as pd
import matplotlib.pyplot as plt


def graph():
    df = pd.read_csv('data/raw/AAPL.csv')
    df.plot(y="Open")
    plt.yscale('linear')
    plt.ylabel('Opening Price (USD)')
    plt.xlabel('Day')
    plt.title("Apple Opening Price Over Five Years")
    plt.show()


if __name__ == '__main__':
    graph()
