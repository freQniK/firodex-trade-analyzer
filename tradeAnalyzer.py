#!/usr/bin/env python3
"""
Crypto Trade Analyzer
Analyzes trade data from CSV file, fetches current prices, and generates a visual report.
Handles bidirectional trades (buying and selling).
"""

import pandas as pd
import requests
from datetime import datetime
import argparse
import sys
import os
import subprocess
import platform
from pathlib import Path
import scrtxxs
import random

# Handle matplotlib backend before importing pyplot
import matplotlib
# Try to use an interactive backend, fall back to Agg if not available
try:
    if platform.system() == 'Darwin':  # macOS
        matplotlib.use('MacOSX')
    elif platform.system() == 'Windows':
        matplotlib.use('TkAgg')
    else:  # Linux
        matplotlib.use('TkAgg')
except Exception:
    matplotlib.use('Agg')  # Non-interactive fallback

import matplotlib.pyplot as plt

def normalize_coin_symbol(coin):
    """Normalize coin symbols (remove -segwit suffix, etc.)."""
    if pd.isna(coin):
        return coin
    coin = str(coin).upper().strip()
    # Remove common suffixes
    for suffix in ['-SEGWIT', '-BEP20', '-ERC20', '-TRC20', '-PLG20']:
        if coin.endswith(suffix):
            coin = coin[:-len(suffix)]
    return coin

def fetch_prices():
    """Fetch current prices from CoinStats API."""
    N = random.randint(0,len(scrtxxs.COINSTATS_API_KEYS)-1)
    API_KEY = scrtxxs.COINSTATS_API_KEYS[N]
    # Mapping of common coin symbols to CoinStats IDs
    # CoinStats typically uses lowercase names or IDs
    CSAPPMAP = {"arrr" : "pirate-chain",
                "usdt" : "tether",
                "usdc" : "usd-coin",
                "firo" : "zcoin",
                "ltc"  : "litecoin",
                "zec"  : "zcash",
                "pivx" : "pivx",
                "btc"  : "bitcoin",
                "kmd"  : "komodo",
                "dash" : "dash"
                }

    
    # CoinStats API endpoint for coin data
    url = "https://openapiv1.coinstats.app/coins/%s"

    headers = {
        "accept": "application/json",
        "X-API-KEY": API_KEY
    }
    PriceDict = {}
    for key,value in CSAPPMAP.items():            
        try:
            r = requests.get(url % value, headers=headers)
            print(r.json())
            coin_price = r.json()['price']
            PriceDict[key.upper()] = coin_price
        except Exception:
            PriceDict[key.upper()] = 0.0
            
    return PriceDict

def load_trade_data(filepath, start_date=None):
    """Load and parse the trade data from CSV file."""
    filepath = Path(filepath)

    if not filepath.exists():
        print(f"Error: File '{filepath}' not found.")
        sys.exit(1)

    # Detect delimiter
    with open(filepath, 'r') as f:
        first_line = f.readline()
        delimiter = '\t' if '\t' in first_line else ','

    try:
        df = pd.read_csv(filepath, sep=delimiter)

        # Normalize column names
        df.columns = [col.strip() for col in df.columns]

        # Map to standard column names
        column_mapping = {
            'Date': 'datetime',
            'BaseCoin': 'base_coin',
            'BaseAmount': 'base_amount',
            'Status': 'status',
            'RelCoin': 'rel_coin',
            'RelAmount': 'rel_amount'
        }

        df = df.rename(columns=column_mapping)

        # Parse datetime
        df['datetime'] = pd.to_datetime(df['datetime'])
        df['date'] = df['datetime'].dt.date

        # Filter by start date if provided
        if start_date:
            df = df[df['datetime'] >= start_date]
            print(f"Filtering trades from {start_date.strftime('%Y-%m-%d')} onward")

        # Normalize coin symbols
        df['base_coin'] = df['base_coin'].apply(normalize_coin_symbol)
        df['rel_coin'] = df['rel_coin'].apply(normalize_coin_symbol)

        # Ensure numeric columns
        df['base_amount'] = pd.to_numeric(df['base_amount'], errors='coerce')
        df['rel_amount'] = pd.to_numeric(df['rel_amount'], errors='coerce')

        # Filter only successful trades
        df['status'] = df['status'].str.lower().str.strip()
        df = df[df['status'] == 'successful']

        # Remove rows with NaN values
        df = df.dropna(subset=['base_amount', 'rel_amount'])

        print(f"Loaded {len(df)} successful trades")

        return df

    except Exception as e:
        print(f"Error loading CSV file: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

def parse_date(date_string):
    """Parse a date string in various formats."""
    formats = [
        '%Y-%m-%d',      # 2026-01-15
        '%m/%d/%Y',      # 01/15/2026
        '%m/%d/%y',      # 01/15/26
        '%d-%m-%Y',      # 15-01-2026
        '%Y/%m/%d',      # 2026/01/15
        '%b %d, %Y',     # Jan 15, 2026
        '%B %d, %Y',     # January 15, 2026
    ]

    for fmt in formats:
        try:
            return datetime.strptime(date_string, fmt)
        except ValueError:
            continue

    raise argparse.ArgumentTypeError(
        f"Invalid date format: '{date_string}'. "
        f"Use YYYY-MM-DD, MM/DD/YYYY, or MM/DD/YY"
    )


def analyze_trading_pairs(df):
    """
    Analyze all trading pairs and calculate summaries.
    Returns a dictionary of trading pair analyses.
    """
    # Get all unique trading pairs
    pairs = df.groupby(['base_coin', 'rel_coin']).size().reset_index(name='count')

    analyses = {}

    for _, pair in pairs.iterrows():
        base = pair['base_coin']
        rel = pair['rel_coin']
        pair_key = f"{base}→{rel}"

        # Filter trades for this pair
        pair_df = df[(df['base_coin'] == base) & (df['rel_coin'] == rel)].copy()

        # Daily summary
        daily = pair_df.groupby('date').agg({
            'base_amount': 'sum',
            'rel_amount': 'sum'
        }).reset_index()
        daily = daily.sort_values('date')

        total_base = pair_df['base_amount'].sum()
        total_rel = pair_df['rel_amount'].sum()

        analyses[pair_key] = {
            'base_coin': base,
            'rel_coin': rel,
            'daily': daily,
            'total_base': total_base,
            'total_rel': total_rel,
            'trade_count': len(pair_df)
        }

    return analyses

def calculate_conversion_analysis(pair_data, prices):
    """
    Calculate conversion analysis for a trading pair.
    Shows what you spent vs what you got, and current valuations.
    """
    base_coin = pair_data['base_coin']
    rel_coin = pair_data['rel_coin']
    total_base = pair_data['total_base']  # What you spent
    total_rel = pair_data['total_rel']    # What you received

    base_price = prices.get(base_coin, 0)
    rel_price = prices.get(rel_coin, 0)

    if base_price > 0 and rel_price > 0:
        # USD value of what you spent
        base_usd_value = total_base * base_price

        # USD value of what you received
        rel_usd_value = total_rel * rel_price

        # What the spent base coin would buy NOW at current rates
        base_could_buy_rel = base_usd_value / rel_price

        # What the received rel coin is worth in base coin NOW
        rel_worth_in_base = rel_usd_value / base_price

        # Net gain/loss
        usd_gain_loss = rel_usd_value - base_usd_value
        rel_gain_loss = total_rel - base_could_buy_rel
        base_gain_loss = rel_worth_in_base - total_base

        return {
            'base_usd_value': base_usd_value,
            'rel_usd_value': rel_usd_value,
            'base_could_buy_rel': base_could_buy_rel,
            'rel_worth_in_base': rel_worth_in_base,
            'usd_gain_loss': usd_gain_loss,
            'rel_gain_loss': rel_gain_loss,
            'base_gain_loss': base_gain_loss,
            'base_price': base_price,
            'rel_price': rel_price
        }

    return None

def create_report_figure(pair_analyses, prices):
    """Create a matplotlib figure with the report."""
    num_pairs = len(pair_analyses)

    if num_pairs == 0:
        print("No trade data to display.")
        return None

    # Calculate figure size
    cols = min(2, num_pairs)
    rows = (num_pairs + 1) // 2
    fig_width = 8 * cols
    fig_height = 7 * rows + 2

    fig = plt.figure(figsize=(fig_width, fig_height))
    fig.patch.set_facecolor('#1a1a2e')

    # Title
    fig.suptitle('Crypto Trade Analysis Report', fontsize=20, fontweight='bold', 
                 color='#00d4ff', y=0.98)

    # Timestamp
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    fig.text(0.5, 0.96, f'Generated: {timestamp}', ha='center', fontsize=10, color='#888888')

    # Price info
    displayed_coins = set()
    for pair_data in pair_analyses.values():
        displayed_coins.add(pair_data['base_coin'])
        displayed_coins.add(pair_data['rel_coin'])

    price_parts = []
    for coin in sorted(displayed_coins):
        if coin in prices and prices[coin] > 0:
            price_parts.append(f"{coin}: ${prices[coin]:.4f}")

    price_text = "Current Prices: " + " | ".join(price_parts)
    fig.text(0.5, 0.94, price_text, ha='center', fontsize=11, color='#00ff88')

    for idx, (pair_key, pair_data) in enumerate(pair_analyses.items()):
        base_coin = pair_data['base_coin']
        rel_coin = pair_data['rel_coin']
        daily_df = pair_data['daily']
        total_base = pair_data['total_base']
        total_rel = pair_data['total_rel']

        analysis = calculate_conversion_analysis(pair_data, prices)

        # Position calculation
        col = idx % 2
        row = idx // 2

        left_margin = 0.03 + (col * 0.50)
        bottom_margin = 0.88 - ((row + 1) * 0.45)

        # Daily trades table
        ax1 = fig.add_axes([left_margin, bottom_margin + 0.22, 0.45, 0.18])
        ax1.set_facecolor('#16213e')
        ax1.axis('off')
        ax1.set_title(f'{pair_key} Daily Trades ({pair_data["trade_count"]} trades)', 
                      fontsize=13, fontweight='bold', color='#ff6b6b', pad=10)

        # Build table data
        table_data = [['Date', f'{base_coin} Spent', f'{rel_coin} Received']]
        for _, row_data in daily_df.iterrows():
            date_str = row_data['date'].strftime('%m/%d/%y')
            table_data.append([
                date_str,
                f"{row_data['base_amount']:.8f}",
                f"{row_data['rel_amount']:.8f}"
            ])
        table_data.append(['TOTAL', f"{total_base:.8f}", f"{total_rel:.8f}"])

        # Limit rows if too many
        if len(table_data) > 12:
            shortened = table_data[:6] + [['...', '...', '...']] + table_data[-6:]
            table_data = shortened

        table = ax1.table(
            cellText=table_data,
            loc='center',
            cellLoc='center',
            colWidths=[0.25, 0.37, 0.38]
        )
        table.auto_set_font_size(False)
        table.set_fontsize(8)
        table.scale(1, 1.4)

        # Style table
        for i, table_row in enumerate(table_data):
            for j in range(len(table_row)):
                cell = table[(i, j)]
                if i == 0:
                    cell.set_facecolor('#0f3460')
                    cell.set_text_props(color='#00d4ff', fontweight='bold')
                elif i == len(table_data) - 1:
                    cell.set_facecolor('#1a1a2e')
                    cell.set_text_props(color='#00ff88', fontweight='bold')
                elif '...' in str(table_row[0]):
                    cell.set_facecolor('#16213e')
                    cell.set_text_props(color='#666666')
                else:
                    cell.set_facecolor('#16213e')
                    cell.set_text_props(color='white')
                cell.set_edgecolor('#0f3460')

        # Analysis section
        ax2 = fig.add_axes([left_margin, bottom_margin, 0.45, 0.20])
        ax2.set_facecolor('#16213e')
        ax2.axis('off')
        ax2.set_title(f'{pair_key} Value Analysis', fontsize=13, fontweight='bold', 
                      color='#ff6b6b', pad=10)

        if analysis:
            analysis_data = [
                ['Metric', 'Amount', 'USD Value'],
                [f'{base_coin} Spent', 
                 f"{total_base:.8f}", 
                 f"${analysis['base_usd_value']:.2f}"],
                [f'{rel_coin} Received', 
                 f"{total_rel:.8f}", 
                 f"${analysis['rel_usd_value']:.2f}"],
                ['', '', ''],
                [f'{base_coin} would buy now', 
                 f"{analysis['base_could_buy_rel']:.8f} {rel_coin}", 
                 ''],
                [f'{rel_coin} worth in {base_coin}', 
                 f"{analysis['rel_worth_in_base']:.8f} {base_coin}", 
                 ''],
                ['', '', ''],
                ['USD Gain/Loss', 
                 '', 
                 f"${analysis['usd_gain_loss']:+.2f}"],
                [f'{rel_coin} vs Current Rate', 
                 f"{analysis['rel_gain_loss']:+.8f}", 
                 ''],
            ]

            table2 = ax2.table(
                cellText=analysis_data,
                loc='center',
                cellLoc='center',
                colWidths=[0.45, 0.35, 0.20]
            )
            table2.auto_set_font_size(False)
            table2.set_fontsize(8)
            table2.scale(1, 1.3)

            for i, table_row in enumerate(analysis_data):
                for j in range(len(table_row)):
                    cell = table2[(i, j)]
                    if i == 0:
                        cell.set_facecolor('#0f3460')
                        cell.set_text_props(color='#00d4ff', fontweight='bold')
                    elif i >= 7:
                        cell.set_facecolor('#1a1a2e')
                        text = str(table_row[j]) if j < len(table_row) else ''
                        if text and ('+' in text or '-' in text):
                            is_positive = '+' in text and not text.startswith('-')
                            color = '#00ff88' if is_positive else '#ff6b6b'
                            cell.set_text_props(color=color, fontweight='bold')
                        else:
                            cell.set_text_props(color='white')
                    else:
                        cell.set_facecolor('#16213e')
                        cell.set_text_props(color='white')
                    cell.set_edgecolor('#0f3460')
        else:
            ax2.text(0.5, 0.5, f"Price data not available", 
                     ha='center', va='center', color='#ff6b6b', fontsize=12)

    # Summary at bottom
    summary_text = "Positive USD = profit at current prices | "
    summary_text += "Positive vs Current Rate = you got more than today's rate would give"
    fig.text(0.5, 0.02, summary_text, ha='center', fontsize=10, color='#888888', style='italic')

    return fig

def print_text_report(pair_analyses, prices):
    """Print a text summary of the report."""
    print("\n" + "=" * 80)
    print("TRADE ANALYSIS SUMMARY")
    print("=" * 80)

    for pair_key, pair_data in pair_analyses.items():
        base_coin = pair_data['base_coin']
        rel_coin = pair_data['rel_coin']
        daily_df = pair_data['daily']
        total_base = pair_data['total_base']
        total_rel = pair_data['total_rel']

        print(f"\n{'─' * 70}")
        print(f"{pair_key} ({pair_data['trade_count']} trades)")
        print('─' * 70)
        print(f"{'Date':<12} {base_coin + ' Spent':>20} {rel_coin + ' Received':>22}")
        print('─' * 70)

        for _, row in daily_df.iterrows():
            print(f"{row['date'].strftime('%m/%d/%y'):<12} "
                  f"{row['base_amount']:>20.8f} {row['rel_amount']:>22.8f}")

        print('─' * 70)
        print(f"{'TOTAL':<12} {total_base:>20.8f} {total_rel:>22.8f}")

        analysis = calculate_conversion_analysis(pair_data, prices)

        if analysis:
            print(f"\n{'Value Analysis':^70}")
            print('─' * 70)
            print(f"{base_coin} spent value:     ${analysis['base_usd_value']:.2f}")
            print(f"{rel_coin} received value:  ${analysis['rel_usd_value']:.2f}")
            print()
            print(f"{base_coin} would buy now:   {analysis['base_could_buy_rel']:.8f} {rel_coin}")
            print(f"{rel_coin} worth in {base_coin}:    {analysis['rel_worth_in_base']:.8f} {base_coin}")
            print()

            # Colored output
            usd_color = '\033[92m' if analysis['usd_gain_loss'] >= 0 else '\033[91m'
            rel_color = '\033[92m' if analysis['rel_gain_loss'] >= 0 else '\033[91m'
            reset = '\033[0m'

            print(f"USD Gain/Loss:         {usd_color}${analysis['usd_gain_loss']:+.2f}{reset}")
            print(f"{rel_coin} vs Current Rate: {rel_color}{analysis['rel_gain_loss']:+.8f}{reset}")
        else:
            print(f"\n  ⚠ Price data not available for this pair")

def generate_overall_summary(pair_analyses, prices):
    """Generate an overall summary across all trading pairs."""
    print("\n" + "=" * 80)
    print("OVERALL PORTFOLIO SUMMARY")
    print("=" * 80)

    # Track net position for each coin
    coin_flows = {}
    total_usd_gain_loss = 0

    for pair_key, pair_data in pair_analyses.items():
        base_coin = pair_data['base_coin']
        rel_coin = pair_data['rel_coin']
        total_base = pair_data['total_base']
        total_rel = pair_data['total_rel']

        # Track outflows (spent)
        if base_coin not in coin_flows:
            coin_flows[base_coin] = {'in': 0, 'out': 0}
        coin_flows[base_coin]['out'] += total_base

        # Track inflows (received)
        if rel_coin not in coin_flows:
            coin_flows[rel_coin] = {'in': 0, 'out': 0}
        coin_flows[rel_coin]['in'] += total_rel

        analysis = calculate_conversion_analysis(pair_data, prices)
        if analysis:
            total_usd_gain_loss += analysis['usd_gain_loss']

    print(f"\n{'Coin':<10} {'Received':>18} {'Spent':>18} {'Net':>18} {'USD Value':>14}")
    print('─' * 80)

    total_net_usd = 0
    for coin, flows in sorted(coin_flows.items()):
        net = flows['in'] - flows['out']
        coin_price = prices.get(coin, 0)
        net_usd = net * coin_price if coin_price > 0 else 0
        total_net_usd += net_usd

        net_color = '\033[92m' if net >= 0 else '\033[91m'
        reset = '\033[0m'

        usd_str = f"${net_usd:+.2f}" if coin_price > 0 else "N/A"
        print(f"{coin:<10} {flows['in']:>18.8f} {flows['out']:>18.8f} "
              f"{net_color}{net:>+18.8f}{reset} {usd_str:>14}")

    print('─' * 80)
    usd_color = '\033[92m' if total_usd_gain_loss >= 0 else '\033[91m'
    reset = '\033[0m'
    print(f"\nTotal USD Gain/Loss from trades: {usd_color}${total_usd_gain_loss:+.2f}{reset}")

def open_file(filepath):
    """Open a file with the default system application."""
    filepath = str(filepath)
    try:
        if platform.system() == 'Darwin':  # macOS
            subprocess.run(['open', filepath], check=True)
        elif platform.system() == 'Windows':
            os.startfile(filepath)
        else:  # Linux
            subprocess.run(['xdg-open', filepath], check=True)
        return True
    except Exception as e:
        print(f"Could not open file automatically: {e}")
        return False

def show_or_open_report(fig, output_path, no_display=False):
    """Try to show the figure interactively, or open the saved file."""
    # Always save the figure first
    fig.savefig(output_path, dpi=150, bbox_inches='tight', 
                facecolor=fig.get_facecolor(), edgecolor='none')
    print(f"\nReport saved to: {output_path}")

    if no_display:
        plt.close(fig)
        return

    # Check if we have an interactive backend
    backend = matplotlib.get_backend().lower()
    interactive_backends = ['tkagg', 'qt5agg', 'qt4agg', 'gtkagg', 'macosx', 'wxagg']

    is_interactive = any(ib in backend for ib in interactive_backends)

    if is_interactive:
        try:
            plt.show()
            return
        except Exception as e:
            print(f"Could not display interactively: {e}")

    # Fall back to opening the saved file
    print("Opening report in default image viewer...")
    plt.close(fig)

    if not open_file(output_path):
        print(f"\nPlease open the file manually: {output_path}")

def create_sample_csv(filepath):
    """Create a sample CSV file for testing."""
    sample_data = """Date    BaseCoin    BaseAmount  Status  RelCoin RelAmount
2026-02-27 00:12:14    LTC-segwit  0.84096986  successful  FIRO    61.90083298
2026-02-26 13:47:01    LTC-segwit  0.10306801  successful  FIRO    7.58647378
2026-02-26 10:52:19    LTC-segwit  0.66354121  successful  FIRO    49.75384896
2026-02-25 22:58:21    LTC-segwit  0.13749836  successful  FIRO    10.50632371
2026-02-13 11:57:55    LTC-segwit  0.49012366  successful  ARRR    99.7585353
2026-02-11 22:16:16    LTC-segwit  0.70122977  successful  ARRR    136.00689204
2026-01-16 13:08:37    ARRR    18.89426956 successful  FIRO    6
2026-01-16 08:36:15    LTC-segwit  0.05276364  successful  ARRR    6.39841296
2026-01-16 04:58:02    ARRR    9.05127491  successful  FIRO    2.56514851
2026-01-15 23:45:49    ARRR    23.38223025 successful  FIRO    8.5
2026-01-17 14:26:38    LTC-segwit  0.58254739  failed  ARRR    101.69579066
2026-01-16 07:46:30    LTC-segwit  0.05276364  failed  ARRR    6.39277498"""

    with open(filepath, 'w') as f:
        f.write(sample_data)
    print(f"Sample CSV file created: {filepath}")

def main():
    parser = argparse.ArgumentParser(
        description='Analyze crypto trade data and generate a visual report.',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python trade_analyzer.py trades.csv
  python trade_analyzer.py trades.csv -o my_report.png
  python trade_analyzer.py trades.csv --start-date 2026-01-01
  python trade_analyzer.py trades.csv -s 01/15/26
  python trade_analyzer.py --create-sample

CSV Format (tab or comma separated, with header):
  Date, BaseCoin, BaseAmount, Status, RelCoin, RelAmount

  BaseCoin = What you spent
  RelCoin = What you received
  Only 'successful' trades are processed

Example CSV row:
  2026-02-27 00:12:14    LTC-segwit  0.84096986  successful  FIRO    61.90083298
        """
    )

    parser.add_argument('csv_file', nargs='?', default='Trades.csv',
                        help='Path to the CSV file (default: Trades.csv)')
    parser.add_argument('-o', '--output', default='trade_report.png',
                        help='Output filename for report image (default: trade_report.png)')
    parser.add_argument('-s', '--start-date', type=parse_date, default=None,
                        help='Only analyze trades from this date onward (e.g., 2026-01-01, 01/15/26)')
    parser.add_argument('--no-image', action='store_true',
                        help='Skip generating the image report')
    parser.add_argument('--no-display', action='store_true',
                        help='Do not display/open the report (just save it)')
    parser.add_argument('--create-sample', action='store_true',
                        help='Create a sample CSV file and exit')

    args = parser.parse_args()

    if args.create_sample:
        create_sample_csv('sample_trades.csv')
        return

    print("=" * 60)
    print("Crypto Trade Analyzer")
    print("=" * 60)

    # Fetch current prices
    print("\nFetching current prices...")
    prices = fetch_prices()

    # Load trade data
    print(f"\nLoading trade data from: {args.csv_file}")
    df = load_trade_data(args.csv_file, start_date=args.start_date)

    if len(df) == 0:
        print("No successful trades found in the file.")
        sys.exit(1)

    # Show date range of loaded trades
    if len(df) > 0:
        min_date = df['datetime'].min().strftime('%Y-%m-%d')
        max_date = df['datetime'].max().strftime('%Y-%m-%d')
        print(f"Trade date range: {min_date} to {max_date}")

    # Show unique coins found
    all_coins = set(df['base_coin'].unique()) | set(df['rel_coin'].unique())
    print(f"Coins in trades: {', '.join(sorted(all_coins))}")

    # Check for missing prices
    missing = [c for c in all_coins if c not in prices or prices.get(c, 0) == 0]
    if missing:
        print(f"⚠ No price data for: {', '.join(missing)}")

    # Analyze trading pairs
    print("\nAnalyzing trading pairs...")
    pair_analyses = analyze_trading_pairs(df)

    print(f"Found {len(pair_analyses)} trading pairs:")
    for pair_key, data in pair_analyses.items():
        print(f"  {pair_key}: {data['trade_count']} trades")

    # Print text report
    print_text_report(pair_analyses, prices)

    # Generate overall summary
    generate_overall_summary(pair_analyses, prices)

    # Create visualization
    if not args.no_image:
        print("\nGenerating report visualization...")
        fig = create_report_figure(pair_analyses, prices)

        if fig:
            show_or_open_report(fig, args.output, args.no_display)

    print("\nDone!")

if __name__ == "__main__":
    main()