# Crypto Trade Analyzer


A Python tool for analyzing cryptocurrency trade data from CSV exports. Generates detailed reports showing daily summaries, profit/loss calculations, and portfolio flow analysis with current market prices.

## Features


- **Multi-pair analysis** - Handles bidirectional trades across any trading pairs
- **Real-time pricing** - Fetches current prices from CoinStats API
- **Daily aggregation** - Summarizes trades by date and trading pair
- **Profit/Loss calculation** - Compares trade rates vs current market rates
- **Portfolio flow tracking** - Shows net position for each coin
- **Visual reports** - Generates styled PNG report images
- **Date filtering** - Analyze specific time periods



## Installation

```bash
git clone https://github.com/freqnik/firodex-trade-analyzer.git
cd trade-analyzer
pip install pandas matplotlib requests
```




## Configuration

Create a `scrtxxs.py` file with your CoinStats API key(s):

```python
COINSTATS_API_KEYS = ["your-api-key-here"]
```

Get a free API key at [CoinStats](https://coinstats.app/).

## Usage

```bash
# Basic usage
python tradeAnalyzer.py trades.csv

# Specify output file
python tradeAnalyzer.py trades.csv -o report.png

# Filter by start date
python tradeAnalyzer.py trades.csv --start-date 2026-01-01

# Text report only (no image)
python tradeAnalyzer.py trades.csv --no-image

# Save image without opening
python tradeAnalyzer.py trades.csv --no-display
```

### Command Line Options

| Option             | Description                                    |
| ------------------ | ---------------------------------------------- |
| `csv_file`         | Path to CSV trade data (default: `Trades.csv`) |
| `-o, --output`     | Output filename for report image               |
| `-s, --start-date` | Filter trades from this date onward            |
| `--no-image`       | Skip image generation, text report only        |
| `--no-display`     | Save image without opening viewer              |
| `--create-sample`  | Generate a sample CSV file                     |

## CSV Format

Tab or comma-separated file with the following columns: (From FiroDEX - use the export trades option)

| Column       | Description                             |
| ------------ | --------------------------------------- |
| `Date`       | Trade timestamp (`YYYY-MM-DD HH:MM:SS`) |
| `BaseCoin`   | Coin spent (e.g., `LTC-segwit`, `ARRR`) |
| `BaseAmount` | Amount of base coin spent               |
| `Status`     | Trade status (`successful` or `failed`) |
| `RelCoin`    | Coin received                           |
| `RelAmount`  | Amount of coin received                 |

## Supported Coins

Default price support includes:

- LTC, BTC, ETH, FIRO, ARRR, ZEC, XMR, DASH, KMD, PIVX, USDT, USDC

Add additional coins by updating the `CSAPPMAP` dictionary in `fetch_prices()`.

## License

MIT License
```
